"""Serializers and views for PDF Certificates and Class-wise Reports."""

from django.db import transaction
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from apps.academics.models import Division
from apps.accounts.permissions import IsTeacherUser
from apps.activity_logs.services import log_activity
from apps.examinations.models import Examination
from apps.notifications.services import create_notification_for_audience
from apps.results.models import ResultPublication
from apps.results.services import calculate_student_exam_result
from apps.students.models import Student
from rest_framework import serializers
from school_result_system.responses import api_error, api_success

from .models import Certificate
from .pdf_service import generate_class_report_pdf, generate_student_certificate_pdf


class CertificateSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    register_number = serializers.CharField(source="student.register_number", read_only=True)
    examination_name = serializers.CharField(source="examination.name", read_only=True)
    academic_year_name = serializers.CharField(source="examination.academic_year.name", read_only=True)
    school_class_name = serializers.CharField(source="examination.school_class.name", read_only=True)
    division_name = serializers.CharField(source="division.name", read_only=True)

    class Meta:
        model = Certificate
        fields = [
            "id",
            "certificate_number",
            "student",
            "student_name",
            "register_number",
            "examination",
            "examination_name",
            "academic_year_name",
            "school_class_name",
            "division",
            "division_name",
            "issued_at",
        ]


class CertificateViewSet(viewsets.ReadOnlyModelViewSet):
    """Certificate listing, generation, and ownership/publication-verified PDF downloads."""

    permission_classes = [IsAuthenticated]
    serializer_class = CertificateSerializer
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        qs = Certificate.objects.select_related(
            "student",
            "examination",
            "examination__academic_year",
            "examination__school_class",
            "division",
        )
        if hasattr(user, "teacher_profile") and user.teacher_profile.is_active:
            params = self.request.query_params
            if params.get("examination"):
                qs = qs.filter(examination_id=params["examination"])
            if params.get("division"):
                qs = qs.filter(division_id=params["division"])
            if params.get("student"):
                qs = qs.filter(student_id=params["student"])
            return qs

        if hasattr(user, "student_profile") and user.student_profile.is_active:
            published_pairs = set(
                ResultPublication.objects.filter(
                    status="published",
                    needs_republication=False,
                ).values_list("examination_id", "division_id")
            )
            student_certs = qs.filter(student__student_profile=user.student_profile)
            allowed_ids = [
                c.id for c in student_certs if (c.examination_id, c.division_id) in published_pairs
            ]
            return qs.filter(id__in=allowed_ids)

        return qs.none()

    def list(self, request, *args, **kwargs):
        user = request.user
        if hasattr(user, "student_profile") and user.student_profile.is_active:
            student = Student.objects.filter(
                student_profile=user.student_profile,
                is_active=True,
            ).first()
            if student:
                published_pubs = ResultPublication.objects.select_related("examination").filter(
                    division=student.division,
                    examination__academic_year=student.academic_year,
                    examination__school_class=student.school_class,
                    status="published",
                    needs_republication=False,
                )
                for pub in published_pubs:
                    Certificate.objects.get_or_create(
                        student=student,
                        examination=pub.examination,
                        defaults={
                            "division": student.division,
                            "certificate_number": f"CERT-{pub.examination_id}-{student.id}",
                            "issued_by": pub.published_by,
                        },
                    )
        qs = self.get_queryset()
        return api_success(data=self.get_serializer(qs, many=True).data)

    def retrieve(self, request, *args, **kwargs):
        return api_success(data=self.get_serializer(self.get_object()).data)

    def _verify_cert_access_and_published(self, request, cert):
        user = request.user
        is_teacher = hasattr(user, "teacher_profile") and user.teacher_profile.is_active
        if not is_teacher:
            if not hasattr(user, "student_profile") or cert.student.student_profile_id != user.student_profile.id:
                return api_error(message="You are not authorized to access this certificate.", status_code=403)

        pub = ResultPublication.objects.filter(
            examination=cert.examination,
            division=cert.division,
            status="published",
        ).first()
        if not pub:
            return api_error(
                message="Certificate is only available when the corresponding result is published.",
                status_code=403,
                code="result_not_published",
            )
        if pub.needs_republication:
            return api_error(
                message="Result marks were updated and require republishing before the certificate can be downloaded.",
                status_code=403,
                code="result_needs_republication",
            )
        return None

    @action(detail=True, methods=["get"], url_path="preview")
    def preview(self, request, pk=None):
        """Return structured certificate data for HTML preview after ownership and publication checks."""
        cert = self.get_object()
        err = self._verify_cert_access_and_published(request, cert)
        if err:
            return err

        calc = calculate_student_exam_result(cert.student, cert.examination)
        return api_success(
            data={
                "id": cert.id,
                "certificate_number": cert.certificate_number,
                "issued_at": cert.issued_at.isoformat(),
                "school_name": "VIVEKODAYAM BHSS, THRISSUR",
                "school_address": "Thrissur, Kerala, India",
                "student_name": cert.student.full_name,
                "register_number": cert.student.register_number,
                "school_class_name": cert.examination.school_class.name,
                "division_name": cert.division.name,
                "examination_name": cert.examination.name,
                "academic_year_name": cert.examination.academic_year.name,
                "subjects": calc["subjects"],
                "total_marks_obtained": calc["total_marks_obtained"],
                "total_max_marks": calc["total_max_marks"],
                "percentage": calc["percentage"],
                "grade": calc["grade"],
                "result_status": calc["result_status"],
            }
        )

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        """Download PDF certificate after verifying ownership and published status."""
        cert = self.get_object()
        err = self._verify_cert_access_and_published(request, cert)
        if err:
            return err

        buffer = generate_student_certificate_pdf(cert.student, cert.examination, certificate=cert)
        filename = f"marksheet_{cert.student.register_number}_{cert.examination_id}.pdf"
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    @action(detail=False, methods=["post"], url_path="generate", permission_classes=[IsTeacherUser])
    def generate(self, request):
        """Generate Certificate records for a published division (or single student) and notify."""
        exam_id = request.data.get("examination")
        div_id = request.data.get("division")
        student_id = request.data.get("student_id")

        if not exam_id or not div_id:
            return api_error(message="Both 'examination' and 'division' are required.", status_code=400)

        examination = Examination.objects.select_related("academic_year", "school_class").filter(pk=exam_id).first()
        division = Division.objects.filter(pk=div_id).first()
        if not examination or not division:
            return api_error(message="Examination or division not found.", status_code=404)

        is_published = ResultPublication.objects.filter(
            examination=examination, division=division, status="published"
        ).exists()
        if not is_published:
            return api_error(
                message="Certificates can only be generated after results are published.",
                status_code=400,
                code="not_published",
            )

        students = Student.objects.filter(
            academic_year=examination.academic_year,
            school_class=examination.school_class,
            division=division,
            is_active=True,
        )
        if student_id:
            students = students.filter(pk=student_id)

        if not students.exists():
            return api_error(message="No matching students found.", status_code=404)

        created_certs = []
        with transaction.atomic():
            for stu in students:
                cert, _ = Certificate.objects.get_or_create(
                    student=stu,
                    examination=examination,
                    defaults={
                        "division": division,
                        "certificate_number": f"CERT-{examination.id}-{stu.id}",
                        "issued_by": request.user,
                    },
                )
                created_certs.append(cert)

            log_activity(
                actor=request.user,
                action="certificates_generated",
                description=f"Generated {len(created_certs)} certificate(s) for {examination.name} ({division.name}).",
                metadata={"examination_id": examination.id, "division_id": division.id},
            )

        # Automatic notification for certificate availability
        if student_id:
            create_notification_for_audience(
                title=f"Certificate Available: {examination.name}",
                message=f"Your mark sheet / certificate for {examination.name} is now available for download.",
                target_type="student",
                target_student=students.first(),
                notification_type="certificate_available",
                created_by=request.user,
            )
        else:
            create_notification_for_audience(
                title=f"Certificates Available: {examination.name}",
                message=f"Mark sheets / certificates for {examination.name} ({examination.school_class.name} - {division.name}) are now available.",
                target_type="division",
                target_division=division,
                notification_type="certificate_available",
                created_by=request.user,
            )

        return api_success(
            data=CertificateSerializer(created_certs, many=True).data,
            message=f"Generated {len(created_certs)} certificate(s) successfully.",
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["get"], url_path="class-report", permission_classes=[IsTeacherUser])
    def class_report(self, request):
        """Download class/division-wise PDF summary report (Teacher only)."""
        exam_id = request.query_params.get("examination")
        div_id = request.query_params.get("division")
        if not exam_id or not div_id:
            return api_error(message="Both 'examination' and 'division' query parameters are required.", status_code=400)

        examination = Examination.objects.select_related("academic_year", "school_class").filter(pk=exam_id).first()
        division = Division.objects.filter(pk=div_id).first()
        if not examination or not division:
            return api_error(message="Examination or division not found.", status_code=404)

        buffer = generate_class_report_pdf(examination, division)
        filename = f"class_report_{examination.school_class.name}_{division.name}.pdf".replace(" ", "_")
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
