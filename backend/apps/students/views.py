"""API views for Student Management, permanent deletion, and Excel import."""

from io import BytesIO
from pathlib import Path

from django.apps import apps
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, parser_classes, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from apps.academics.models import AcademicYear, Class, Division
from apps.accounts.permissions import IsStudentUser, IsTeacherUser
from apps.accounts.serializers import build_user_payload
from apps.activity_logs.services import log_activity
from school_result_system.responses import api_error, api_success

from .excel_service import (
    build_error_report_workbook,
    build_student_template_workbook,
    validate_and_parse_student_excel,
)
from .models import Student
from .serializers import (
    BulkDeleteStudentsSerializer,
    ClassDeleteStudentsSerializer,
    StudentSerializer,
)
from .services import (
    create_student_record,
    permanently_delete_students,
    update_student_record,
)


class StudentPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


@api_view(["GET"])
@permission_classes([IsStudentUser])
def student_me(request):
    """Return the authenticated student's own profile and academic identity."""
    profile = request.user.student_profile
    student = (
        Student.objects.select_related(
            "school_class", "division", "academic_year", "student_profile"
        )
        .filter(student_profile=profile, is_active=True)
        .first()
    )
    payload = build_user_payload(request.user)
    if student:
        payload.update(
            {
                "student_id": student.id,
                "full_name": student.full_name,
                "register_number": student.register_number,
                "school_class": student.school_class_id,
                "school_class_name": student.school_class.name,
                "division": student.division_id,
                "division_name": student.division.name,
                "academic_year": student.academic_year_id,
                "academic_year_name": student.academic_year.name if student.academic_year else None,
                "photo_url": request.build_absolute_uri(student.photo.url) if student.photo else None,
            }
        )
    return api_success(data=payload)


ALLOWED_PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PHOTO_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB


@api_view(["POST", "PATCH", "DELETE"])
@permission_classes([IsStudentUser])
@parser_classes([MultiPartParser, FormParser])
def student_me_photo(request):
    """Upload, replace, or remove the authenticated student's own profile photograph."""
    student = Student.objects.filter(
        student_profile=request.user.student_profile,
        is_active=True,
    ).first()
    if not student:
        return api_error(message="Student record not found.", status_code=status.HTTP_404_NOT_FOUND)

    if request.method == "DELETE":
        if student.photo:
            old_name = student.photo.name
            storage = student.photo.storage
            student.photo = None
            student.save(update_fields=["photo", "updated_at"])
            if old_name and storage.exists(old_name):
                storage.delete(old_name)
        return api_success(data={"photo_url": None}, message="Profile photo removed.")

    uploaded = request.FILES.get("photo")
    if not uploaded:
        return api_error(
            message="Please select a photo file to upload.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="photo_required",
        )

    if uploaded.size > MAX_PHOTO_BYTES:
        return api_error(
            message="Photo file size must be 5 MB or smaller.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="photo_too_large",
        )

    ext = Path(uploaded.name or "").suffix.lower()
    if ext not in ALLOWED_PHOTO_EXTENSIONS:
        return api_error(
            message="Unsupported image type. Please upload JPG, JPEG, PNG, or WebP.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_photo_type",
        )

    try:
        raw_bytes = uploaded.read()
        with Image.open(BytesIO(raw_bytes)) as img_check:
            img_format = (img_check.format or "").upper()
            img_check.verify()
        if img_format not in ALLOWED_PHOTO_FORMATS:
            return api_error(
                message="Unsupported image format. Please upload JPG, JPEG, PNG, or WebP.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="invalid_photo_format",
            )
        with Image.open(BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P") and img_format == "JPEG":
                img = img.convert("RGB")
            out_buffer = BytesIO()
            save_fmt = "WEBP" if img_format == "WEBP" else ("PNG" if img_format == "PNG" else "JPEG")
            save_ext = ".webp" if save_fmt == "WEBP" else (".png" if save_fmt == "PNG" else ".jpg")
            img.save(out_buffer, format=save_fmt, quality=90 if save_fmt != "PNG" else None)
            out_bytes = out_buffer.getvalue()
    except (UnidentifiedImageError, OSError, ValueError):
        return api_error(
            message="Invalid or corrupted image file.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="corrupted_image",
        )

    old_name = student.photo.name if student.photo else None
    storage = student.photo.storage if student.photo else None

    student.photo.save(f"photo{save_ext}", ContentFile(out_bytes), save=True)

    if old_name and old_name != student.photo.name and storage and storage.exists(old_name):
        storage.delete(old_name)

    return api_success(
        data={"photo_url": request.build_absolute_uri(student.photo.url)},
        message="Profile photo updated successfully.",
    )


class StudentViewSet(viewsets.ModelViewSet):
    """Teacher-only CRUD, permanent deletion, and Excel import endpoints for students."""

    permission_classes = [IsTeacherUser]
    serializer_class = StudentSerializer
    pagination_class = StudentPagination
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        qs = Student.objects.select_related(
            "school_class",
            "division",
            "academic_year",
            "student_profile",
        ).prefetch_related(
            "enrollments__academic_year",
            "enrollments__school_class",
            "enrollments__division",
        )
        params = self.request.query_params
        search = params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(full_name__icontains=search) | Q(register_number__icontains=search))
        if params.get("school_class"):
            qs = qs.filter(school_class_id=params["school_class"])
        elif params.get("class_id"):
            qs = qs.filter(school_class_id=params["class_id"])
        if params.get("division"):
            qs = qs.filter(division_id=params["division"])
        if params.get("academic_year"):
            qs = qs.filter(academic_year_id=params["academic_year"])
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            total_count = self.paginator.page.paginator.count
            total_pages = self.paginator.page.paginator.num_pages
            return api_success(
                data=serializer.data,
                meta={
                    "count": total_count,
                    "page": self.paginator.page.number,
                    "page_size": self.paginator.get_page_size(request),
                    "total_pages": total_pages,
                    "next": self.paginator.get_next_link(),
                    "previous": self.paginator.get_previous_link(),
                },
            )
        serializer = self.get_serializer(queryset, many=True)
        return api_success(data=serializer.data)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        return api_success(data=self.get_serializer(instance).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        student = create_student_record(
            **serializer.validated_data,
            actor=request.user,
        )
        return api_success(
            data=self.get_serializer(student).data,
            message="Student created successfully with linked login account.",
            status_code=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        student = update_student_record(instance, serializer.validated_data, actor=request.user)
        return api_success(
            data=self.get_serializer(student).data,
            message="Student updated successfully.",
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        deleted = permanently_delete_students(
            Student.objects.filter(pk=instance.pk),
            actor=request.user,
            action="student_deleted",
            description_prefix="Individual student deleted",
        )
        return api_success(
            data={"deleted_count": deleted},
            message="Student and linked account permanently deleted.",
        )

    @action(detail=True, methods=["get"], url_path="deletion-impact")
    def deletion_impact(self, request, pk=None):
        """Return counts of dependent academic records that will be permanently deleted."""
        instance = self.get_object()
        return api_success(
            data={
                "student_id": instance.id,
                "full_name": instance.full_name,
                "register_number": instance.register_number,
                "marks_count": instance.marks.count(),
                "certificates_count": instance.certificates.count(),
                "notifications_count": instance.notifications.count(),
            }
        )

    @action(detail=False, methods=["post"], url_path="bulk-delete")
    def bulk_delete(self, request):
        serializer = BulkDeleteStudentsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = serializer.validated_data["student_ids"]
        qs = Student.objects.filter(pk__in=ids)
        if not qs.exists():
            return api_error(
                message="No matching students found to delete.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="not_found",
            )
        deleted = permanently_delete_students(
            qs,
            actor=request.user,
            action="students_bulk_deleted",
            description_prefix="Bulk student deletion",
        )
        return api_success(
            data={"deleted_count": deleted},
            message=f"Permanently deleted {deleted} student(s) and their linked accounts.",
        )

    @action(detail=False, methods=["get"], url_path="class-delete-impact")
    def class_delete_impact(self, request):
        """Return exact counts of students and dependent records that will be permanently deleted."""
        class_id = request.query_params.get("school_class")
        div_id = request.query_params.get("division")
        year_id = request.query_params.get("academic_year")
        if not class_id or not div_id:
            return api_error(message="school_class and division are required.", status_code=400)

        school_class = Class.objects.filter(pk=class_id).first()
        division = Division.objects.filter(pk=div_id).first()
        if not school_class or not division or division.school_class_id != school_class.id:
            return api_error(message="Invalid class or division.", status_code=400)

        qs = Student.objects.filter(school_class=school_class, division=division)
        if year_id:
            qs = qs.filter(academic_year_id=year_id)
        student_ids = list(qs.values_list("id", flat=True))

        Mark = apps.get_model("marks", "Mark")
        Certificate = apps.get_model("certificates", "Certificate")
        NotificationRecipient = apps.get_model("notifications", "NotificationRecipient")
        Notification = apps.get_model("notifications", "Notification")

        marks_count = Mark.objects.filter(student_id__in=student_ids).count() if student_ids else 0
        certificates_count = Certificate.objects.filter(student_id__in=student_ids).count() if student_ids else 0
        notif_count = (
            NotificationRecipient.objects.filter(student_id__in=student_ids).count()
            + Notification.objects.filter(target_type="student", target_student_id__in=student_ids).count()
        ) if student_ids else 0

        return api_success(
            data={
                "school_class_name": school_class.name,
                "division_name": division.name,
                "students_count": len(student_ids),
                "marks_count": marks_count,
                "certificates_count": certificates_count,
                "notifications_count": notif_count,
            }
        )

    @action(detail=False, methods=["post"], url_path="class-delete")
    def class_delete(self, request):
        serializer = ClassDeleteStudentsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        qs = Student.objects.filter(school_class=data["school_class"])
        desc_parts = [data["school_class"].name]
        if data.get("division"):
            qs = qs.filter(division=data["division"])
            desc_parts.append(f"Division {data['division'].name}")
        if data.get("academic_year"):
            qs = qs.filter(academic_year=data["academic_year"])
            desc_parts.append(data["academic_year"].name)

        deleted = permanently_delete_students(
            qs,
            actor=request.user,
            action="students_class_deleted",
            description_prefix=f"Class/division student deletion ({' - '.join(desc_parts)})",
            metadata={"scope": " - ".join(desc_parts)},
        )
        return api_success(
            data={"deleted_count": deleted},
            message=f"Permanently deleted {deleted} student(s) from {' - '.join(desc_parts)}.",
        )

    @action(detail=False, methods=["get"], url_path="template")
    def download_template(self, request):
        school_class = None
        division = None
        if request.query_params.get("school_class"):
            school_class = Class.objects.filter(pk=request.query_params["school_class"]).first()
        if request.query_params.get("division"):
            division = Division.objects.filter(pk=request.query_params["division"]).first()
        simple = request.query_params.get("simple", "false").lower() in ("true", "1", "yes")

        buffer = build_student_template_workbook(
            school_class=school_class,
            division=division,
            simple=simple,
        )
        response = HttpResponse(
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="student_import_template.xlsx"'
        return response

    @action(detail=False, methods=["post"], url_path="import")
    def import_excel(self, request):
        uploaded_file = request.FILES.get("file")
        if not uploaded_file:
            return api_error(
                message="Please upload an Excel (.xlsx) file.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="missing_file",
            )

        selected_class = None
        selected_division = None
        if request.data.get("school_class"):
            selected_class = Class.objects.filter(pk=request.data["school_class"]).first()
            if not selected_class:
                return api_error(message="Selected class not found.", status_code=400)
        if request.data.get("division"):
            selected_division = Division.objects.filter(pk=request.data["division"]).first()
            if not selected_division:
                return api_error(message="Selected division not found.", status_code=400)
        if selected_class and selected_division and selected_division.school_class_id != selected_class.id:
            return api_error(message="Selected division does not belong to the selected class.", status_code=400)

        academic_year = None
        if request.data.get("academic_year"):
            academic_year = AcademicYear.objects.filter(pk=request.data["academic_year"]).first()
        if academic_year is None:
            academic_year = AcademicYear.objects.filter(is_active=True).first()
        if academic_year is None:
            return api_error(
                message="No active academic year found. Please select or activate an academic year.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="missing_academic_year",
            )

        mode = str(request.data.get("mode", "preview")).strip().lower()
        if mode not in ("preview", "confirm"):
            return api_error(message="Invalid mode. Use 'preview' or 'confirm'.", status_code=400)

        try:
            parsed = validate_and_parse_student_excel(
                uploaded_file,
                selected_class=selected_class,
                selected_division=selected_division,
            )
        except ValueError as exc:
            return api_error(message=str(exc), status_code=status.HTTP_400_BAD_REQUEST, code="invalid_excel")

        # Strip internal date objects before returning JSON
        preview_valid = [
            {k: v for k, v in row.items() if k != "dob_date"} for row in parsed["valid_rows"]
        ]

        if mode == "preview":
            return api_success(
                data={
                    "mode": "preview",
                    "total_rows": parsed["total_rows"],
                    "valid_count": parsed["valid_count"],
                    "invalid_count": parsed["invalid_count"],
                    "valid_rows": preview_valid,
                    "invalid_rows": parsed["invalid_rows"],
                },
                message="Excel file validated. Review the preview before confirming.",
            )

        # Confirm mode: reject entire import if any row is invalid (no partial imports)
        if parsed["invalid_count"] > 0:
            return api_error(
                message=f"Import aborted: {parsed['invalid_count']} invalid row(s) found. Fix errors and re-upload.",
                errors={
                    "invalid_count": parsed["invalid_count"],
                    "invalid_rows": parsed["invalid_rows"],
                },
                status_code=status.HTTP_400_BAD_REQUEST,
                code="import_validation_failed",
            )

        if parsed["valid_count"] == 0:
            return api_error(
                message="No student rows found in the uploaded file.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="empty_import",
            )

        classes_map = {c.id: c for c in Class.objects.all()}
        divisions_map = {d.id: d for d in Division.objects.all()}

        with transaction.atomic():
            created_students = []
            for row in parsed["valid_rows"]:
                student = create_student_record(
                    full_name=row["student_name"],
                    register_number=row["register_number"],
                    school_class=classes_map[row["school_class_id"]],
                    division=divisions_map[row["division_id"]],
                    academic_year=academic_year,
                    date_of_birth=row["dob_date"],
                    phone=row["phone"],
                    email=row["email"],
                    actor=request.user,
                    log=False,
                )
                created_students.append(student)

            log_activity(
                actor=request.user,
                action="students_imported",
                description=f"Imported {len(created_students)} student(s) via Excel.",
                metadata={
                    "imported_count": len(created_students),
                    "academic_year": academic_year.name,
                },
            )

        return api_success(
            data={
                "mode": "confirm",
                "imported_count": len(created_students),
            },
            message=f"Successfully imported {len(created_students)} student(s) with linked accounts.",
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="import-errors")
    def download_error_report(self, request):
        invalid_rows = request.data.get("invalid_rows")
        if not isinstance(invalid_rows, list) or not invalid_rows:
            return api_error(message="No invalid rows provided for error report.", status_code=400)

        buffer = build_error_report_workbook(invalid_rows)
        response = HttpResponse(
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="student_import_errors.xlsx"'
        return response
