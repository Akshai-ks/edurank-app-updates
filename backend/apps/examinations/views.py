"""API views for Examination Management and Grade Configuration."""

from django.db import transaction
from django.db.models.deletion import ProtectedError
from rest_framework import status, viewsets
from rest_framework.decorators import action

from apps.academics.models import ClassSubject
from apps.academics.serializers import ClassSubjectSerializer
from apps.accounts.permissions import IsTeacherUser
from school_result_system.responses import api_error, api_success

from .models import Examination, ExaminationType, ExamSubject, GradeRule, GradingScale
from .serializers import (
    ExaminationSerializer,
    ExaminationTypeSerializer,
    ExamSubjectSerializer,
    GradeRuleSerializer,
    GradingScaleSerializer,
)


class BaseExamViewSet(viewsets.ModelViewSet):
    permission_classes = [IsTeacherUser]
    pagination_class = None

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        return api_success(data=self.get_serializer(qs, many=True).data)

    def retrieve(self, request, *args, **kwargs):
        return api_success(data=self.get_serializer(self.get_object()).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = self.perform_create_instance(serializer)
        return api_success(
            data=self.get_serializer(instance).data,
            message=f"{self.queryset.model._meta.verbose_name.title()} created successfully.",
            status_code=status.HTTP_201_CREATED,
        )

    def perform_create_instance(self, serializer):
        return serializer.save()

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
                message="Cannot delete this record because it is referenced by existing examinations or marks.",
                status_code=status.HTTP_409_CONFLICT,
                code="protected_record",
            )
        return api_success(data=None, message="Deleted successfully.")


class ExaminationTypeViewSet(BaseExamViewSet):
    queryset = ExaminationType.objects.all()
    serializer_class = ExaminationTypeSerializer


class GradingScaleViewSet(BaseExamViewSet):
    queryset = GradingScale.objects.prefetch_related("rules").all()
    serializer_class = GradingScaleSerializer

    def perform_create_instance(self, serializer):
        with transaction.atomic():
            if serializer.validated_data.get("is_default"):
                GradingScale.objects.filter(is_default=True).update(is_default=False)
            return serializer.save()


class GradeRuleViewSet(BaseExamViewSet):
    queryset = GradeRule.objects.select_related("grading_scale").all()
    serializer_class = GradeRuleSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        scale_id = self.request.query_params.get("grading_scale")
        if scale_id:
            qs = qs.filter(grading_scale_id=scale_id)
        return qs


class ExaminationViewSet(BaseExamViewSet):
    queryset = (
        Examination.objects.select_related(
            "academic_year",
            "school_class",
            "exam_type",
            "grading_scale",
        )
        .prefetch_related("divisions", "exam_subjects")
        .all()
    )
    serializer_class = ExaminationSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if params.get("academic_year"):
            qs = qs.filter(academic_year_id=params["academic_year"])
        if params.get("school_class"):
            qs = qs.filter(school_class_id=params["school_class"])
        if params.get("division"):
            qs = qs.filter(divisions__id=params["division"])
        if params.get("exam_type"):
            qs = qs.filter(exam_type_id=params["exam_type"])
        if params.get("publication_status"):
            qs = qs.filter(publication_status=params["publication_status"])
        search = params.get("search", "").strip()
        if search:
            qs = qs.filter(name__icontains=search)
        return qs.distinct()

    def perform_create_instance(self, serializer):
        grading_scale = serializer.validated_data.get("grading_scale")
        if grading_scale is None:
            grading_scale = GradingScale.objects.filter(is_default=True, is_active=True).first()
            return serializer.save(created_by=self.request.user, grading_scale=grading_scale)
        return serializer.save(created_by=self.request.user)

    @action(detail=True, methods=["get"], url_path="available-subjects")
    def available_subjects(self, request, pk=None):
        """Return active ClassSubject assignments matching this examination's year, class, and divisions."""
        exam = self.get_object()
        qs = (
            ClassSubject.objects.select_related(
                "academic_year",
                "school_class",
                "division",
                "subject",
            )
            .filter(
                academic_year=exam.academic_year,
                school_class=exam.school_class,
                division__in=exam.divisions.all(),
                is_active=True,
                subject__is_active=True,
            )
            .order_by("division__name", "subject__name")
        )
        return api_success(data=ClassSubjectSerializer(qs, many=True).data)


class ExamSubjectViewSet(BaseExamViewSet):
    queryset = ExamSubject.objects.select_related(
        "examination",
        "class_subject",
        "class_subject__division",
        "class_subject__subject",
    ).all()
    serializer_class = ExamSubjectSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if params.get("examination"):
            qs = qs.filter(examination_id=params["examination"])
        if params.get("division"):
            qs = qs.filter(class_subject__division_id=params["division"])
        if params.get("school_class"):
            qs = qs.filter(class_subject__school_class_id=params["school_class"])
        if params.get("subject"):
            qs = qs.filter(class_subject__subject_id=params["subject"])
        return qs

    def create(self, request, *args, **kwargs):
        if "items" in request.data and isinstance(request.data["items"], list):
            serializer = self.get_serializer(data=request.data["items"], many=True)
            serializer.is_valid(raise_exception=True)
            with transaction.atomic():
                instances = serializer.save()
            return api_success(
                data=self.get_serializer(instances, many=True).data,
                message=f"Configured {len(instances)} examination subject(s).",
                status_code=status.HTTP_201_CREATED,
            )
        return super().create(request, *args, **kwargs)
