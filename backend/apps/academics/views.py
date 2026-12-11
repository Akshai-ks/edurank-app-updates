"""API views for academic structure management."""

from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from rest_framework import status, viewsets
from rest_framework.decorators import action

from school_result_system.responses import api_error, api_success

from .models import AcademicYear, Class, ClassSubject, Division, Subject
from .permissions import AcademicAccessPermission
from .serializers import (
    AcademicYearSerializer,
    BulkClassSubjectAssignSerializer,
    ClassSerializer,
    ClassSubjectSerializer,
    DivisionSerializer,
    SubjectSerializer,
    SyncDivisionSubjectsSerializer,
)
from .services import sync_division_subjects


def _parse_bool(value):
    if value is None:
        return None
    low = str(value).strip().lower()
    if low in ("true", "1", "yes"):
        return True
    if low in ("false", "0", "no"):
        return False
    return None


class BaseAcademicViewSet(viewsets.ModelViewSet):
    """Shared CRUD envelope and safe deletion handling for academic resources."""

    permission_classes = [AcademicAccessPermission]
    pagination_class = None

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return api_success(data=serializer.data)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return api_success(data=serializer.data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return api_success(
            data=self.get_serializer(instance).data,
            message=f"{self.queryset.model._meta.verbose_name.title()} created successfully.",
            status_code=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return api_success(
            data=self.get_serializer(instance).data,
            message=f"{self.queryset.model._meta.verbose_name.title()} updated successfully.",
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            instance.delete()
        except ProtectedError:
            return api_error(
                message="Cannot delete this record because it is referenced by other academic records. Disable it instead.",
                status_code=status.HTTP_409_CONFLICT,
                code="protected_record",
            )
        return api_success(
            data=None,
            message=f"{self.queryset.model._meta.verbose_name.title()} deleted successfully.",
        )


class AcademicYearViewSet(BaseAcademicViewSet):
    queryset = AcademicYear.objects.all()
    serializer_class = AcademicYearSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        is_active = _parse_bool(self.request.query_params.get("is_active"))
        if is_active is not None:
            qs = qs.filter(is_active=is_active)
        return qs

    @action(detail=True, methods=["post"], url_path="activate")
    def activate(self, request, pk=None):
        """Atomically switch the active academic year while preserving all prior years."""
        target = self.get_object()
        with transaction.atomic():
            AcademicYear.objects.filter(is_active=True).exclude(pk=target.pk).update(
                is_active=False
            )
            if not target.is_active:
                target.is_active = True
                target.save(update_fields=["is_active", "updated_at"])
        return api_success(
            data=self.get_serializer(target).data,
            message=f"Academic year '{target.name}' is now active.",
        )


class ClassViewSet(BaseAcademicViewSet):
    queryset = Class.objects.all()
    serializer_class = ClassSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        is_active = _parse_bool(self.request.query_params.get("is_active"))
        if is_active is not None:
            qs = qs.filter(is_active=is_active)
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(name__icontains=search)
        return qs


class DivisionViewSet(BaseAcademicViewSet):
    queryset = Division.objects.select_related("school_class").all()
    serializer_class = DivisionSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        school_class_id = self.request.query_params.get("school_class") or self.request.query_params.get("class_id")
        if school_class_id:
            qs = qs.filter(school_class_id=school_class_id)
        is_active = _parse_bool(self.request.query_params.get("is_active"))
        if is_active is not None:
            qs = qs.filter(is_active=is_active)
        return qs


class SubjectViewSet(BaseAcademicViewSet):
    queryset = Subject.objects.all()
    serializer_class = SubjectSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        is_active = _parse_bool(self.request.query_params.get("is_active"))
        if is_active is not None:
            qs = qs.filter(is_active=is_active)
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(code__icontains=search))
        return qs


class ClassSubjectViewSet(BaseAcademicViewSet):
    queryset = ClassSubject.objects.select_related(
        "academic_year",
        "school_class",
        "division",
        "subject",
    ).all()
    serializer_class = ClassSubjectSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if params.get("academic_year"):
            qs = qs.filter(academic_year_id=params["academic_year"])
        if params.get("school_class"):
            qs = qs.filter(school_class_id=params["school_class"])
        elif params.get("class_id"):
            qs = qs.filter(school_class_id=params["class_id"])
        if params.get("division"):
            qs = qs.filter(division_id=params["division"])
        if params.get("subject"):
            qs = qs.filter(subject_id=params["subject"])
        is_active = _parse_bool(params.get("is_active"))
        if is_active is not None:
            qs = qs.filter(is_active=is_active)
        return qs

    def create(self, request, *args, **kwargs):
        """Support single-subject or multi-subject (`subject_ids`) atomic assignment."""
        if "subject_ids" in request.data:
            bulk_serializer = BulkClassSubjectAssignSerializer(data=request.data)
            bulk_serializer.is_valid(raise_exception=True)
            data = bulk_serializer.validated_data
            with transaction.atomic():
                created = [
                    ClassSubject.objects.create(
                        academic_year=data["academic_year"],
                        school_class=data["school_class"],
                        division=data["division"],
                        subject=subject,
                        is_active=data["is_active"],
                    )
                    for subject in data["subject_ids"]
                ]
            output = ClassSubjectSerializer(created, many=True)
            return api_success(
                data=output.data,
                message=f"Assigned {len(created)} subject(s) successfully.",
                status_code=status.HTTP_201_CREATED,
            )

        payload = request.data.copy()
        if not payload.get("academic_year"):
            active_year = AcademicYear.objects.filter(is_active=True).first()
            if active_year:
                payload["academic_year"] = active_year.id
        serializer = self.get_serializer(data=payload)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return api_success(
            data=self.get_serializer(instance).data,
            message="Subject assigned successfully.",
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="sync")
    def sync(self, request):
        """Synchronize the complete subject combination for a class and division."""
        serializer = SyncDivisionSubjectsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        qs = sync_division_subjects(
            academic_year=data["academic_year"],
            school_class=data["school_class"],
            division=data["division"],
            subjects=data["subject_ids"],
        )
        return api_success(
            data=ClassSubjectSerializer(qs, many=True).data,
            message="Division subject combination updated successfully.",
        )
