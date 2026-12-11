"""API views for result calculation, publication, unpublication, and Student Portal results."""

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, permission_classes

from apps.academics.models import Division
from apps.accounts.permissions import IsStudentUser, IsTeacherUser
from apps.examinations.models import ExamSubject, Examination
from apps.marks.models import Mark
from apps.students.models import Student
from school_result_system.responses import api_error, api_success

from .models import ResultPublication, ResultRuleConfig
from .serializers import ResultRuleConfigSerializer
from .services import (
    calculate_division_results,
    get_student_dashboard_data,
    get_student_performance_data,
    get_student_published_results,
    publish_division_results,
    unpublish_division_results,
)


def _resolve_exam_and_division(data):
    exam_id = data.get("examination")
    div_id = data.get("division")
    if not exam_id or not div_id:
        return None, None, api_error(
            message="Both 'examination' and 'division' are required.",
            status_code=400,
        )
    examination = Examination.objects.select_related(
        "academic_year", "school_class", "grading_scale"
    ).filter(pk=exam_id).first()
    division = Division.objects.filter(pk=div_id).first()
    if not examination or not division:
        return None, None, api_error(message="Examination or division not found.", status_code=404)
    if not examination.divisions.filter(pk=division.id).exists():
        return None, None, api_error(
            message="Selected division is not part of this examination.",
            status_code=400,
        )
    return examination, division, None


@api_view(["GET"])
@permission_classes([IsTeacherUser])
def teacher_results_preview(request):
    """Calculate and preview results for an examination and division."""
    examination, division, err = _resolve_exam_and_division(request.query_params)
    if err:
        return err
    return api_success(data=calculate_division_results(examination, division))


@api_view(["POST"])
@permission_classes([IsTeacherUser])
def publish_results(request):
    """Publish (or republish) results for a class division examination."""
    examination, division, err = _resolve_exam_and_division(request.data)
    if err:
        return err
    try:
        pub, is_republish = publish_division_results(examination, division, actor=request.user)
    except ValueError as exc:
        return api_error(message=str(exc), status_code=400, code="publication_blocked")

    return api_success(
        data={
            "examination": examination.id,
            "division": division.id,
            "status": pub.status,
            "is_republish": is_republish,
            "published_at": pub.published_at.isoformat(),
        },
        message="Results republished successfully." if is_republish else "Results published successfully.",
    )


@api_view(["POST"])
@permission_classes([IsTeacherUser])
def unpublish_results(request):
    """Unpublish results for a division so corrections can be made."""
    examination, division, err = _resolve_exam_and_division(request.data)
    if err:
        return err
    pub = unpublish_division_results(examination, division, actor=request.user)
    return api_success(
        data={
            "examination": examination.id,
            "division": division.id,
            "status": pub.status,
            "unpublished_at": pub.unpublished_at.isoformat(),
        },
        message="Results unpublished. You can now correct marks and republish.",
    )


@api_view(["GET"])
@permission_classes([IsStudentUser])
def student_my_subjects(request):
    """Return ONLY the subjects actually selected/studied by the authenticated student (no marks/grades)."""
    student = Student.objects.select_related(
        "school_class", "division", "academic_year"
    ).filter(student_profile=request.user.student_profile).first()
    if not student:
        return api_error(message="Student record not found.", status_code=404)

    exam_id = request.query_params.get("examination")
    if exam_id is not None:
        try:
            exam_id = int(exam_id)
        except ValueError:
            return api_error(message="Invalid examination ID.", status_code=400)

    from apps.examinations.models import Examination

    exams_qs = Examination.objects.filter(
        academic_year=student.academic_year,
        school_class=student.school_class,
    )
    if exam_id is not None:
        exams_qs = exams_qs.filter(pk=exam_id)
    exams = list(exams_qs.order_by("-start_date", "-id"))
    if not exams:
        return api_success(data=[])

    exam_ids = [e.id for e in exams]
    published_exam_ids = set(
        ResultPublication.objects.filter(
            division=student.division,
            examination_id__in=exam_ids,
            status="published",
        ).values_list("examination_id", flat=True)
    )

    all_exam_subjects = list(
        ExamSubject.objects.select_related("class_subject__subject")
        .filter(examination_id__in=exam_ids, class_subject__division=student.division)
        .order_by("class_subject__subject__name")
    )
    es_by_exam = {}
    for es in all_exam_subjects:
        es_by_exam.setdefault(es.examination_id, []).append(es)

    student_marks = Mark.objects.filter(
        student=student,
        exam_subject__examination_id__in=exam_ids,
        status__in=("entered", "absent"),
    ).values_list("exam_subject_id", flat=True)
    marked_es_ids = set(student_marks)

    payload = []
    for exam in exams:
        is_published = exam.id in published_exam_ids
        exam_subjects = es_by_exam.get(exam.id, [])
        selected = []
        for es in exam_subjects:
            if es.id in marked_es_ids or (is_published and es.is_compulsory):
                subj = es.class_subject.subject
                selected.append(
                    {
                        "subject_id": subj.id,
                        "subject_name": subj.name,
                        "subject_code": subj.code,
                    }
                )
        if selected:
            payload.append(
                {
                    "examination_id": exam.id,
                    "examination_name": exam.name,
                    "subjects": selected,
                }
            )

    return api_success(data=payload)


@api_view(["GET"])
@permission_classes([IsStudentUser])
def student_my_results(request):
    """Return ONLY published results belonging to the authenticated student."""
    student = Student.objects.select_related(
        "school_class", "division", "academic_year"
    ).filter(student_profile=request.user.student_profile).first()
    if not student:
        return api_error(message="Student record not found.", status_code=404)

    exam_id = request.query_params.get("examination")
    if exam_id is not None:
        try:
            exam_id = int(exam_id)
        except ValueError:
            return api_error(message="Invalid examination ID.", status_code=400)

    results = get_student_published_results(student, examination_id=exam_id)
    if exam_id is not None and not results:
        return api_error(
            message="Published result not found for this examination.",
            status_code=404,
            code="not_published",
        )
    return api_success(data=results)


@api_view(["GET"])
@permission_classes([IsStudentUser])
def student_dashboard(request):
    """Return dashboard summary for the authenticated student."""
    from zoneinfo import ZoneInfo
    from django.utils import timezone

    student = Student.objects.select_related(
        "school_class", "division", "academic_year"
    ).filter(student_profile=request.user.student_profile).first()
    if not student:
        return api_error(message="Student record not found.", status_code=404)

    data = get_student_dashboard_data(student)
    if data.get("student") and data["student"].get("photo_url"):
        data["student"]["photo_url"] = request.build_absolute_uri(data["student"]["photo_url"])
    today_ist = timezone.now().astimezone(ZoneInfo("Asia/Kolkata")).date()
    last_date = request.user.student_profile.last_calendar_reveal_date
    data["daily_calendar_reveal"] = {
        "today_ist": today_ist.isoformat(),
        "last_revealed_date": last_date.isoformat() if last_date else None,
        "should_play": last_date != today_ist,
    }
    return api_success(data=data)


@api_view(["GET"])
@permission_classes([IsStudentUser])
def student_my_performance(request):
    """Return aggregate-only subject comparisons and personal progress for the authenticated student."""
    student = Student.objects.select_related(
        "school_class", "division", "academic_year"
    ).filter(student_profile=request.user.student_profile).first()
    if not student:
        return api_error(message="Student record not found.", status_code=404)

    exam_id = request.query_params.get("examination")
    if exam_id is not None:
        try:
            exam_id = int(exam_id)
        except ValueError:
            return api_error(message="Invalid examination ID.", status_code=400)

    data = get_student_performance_data(student, examination_id=exam_id)
    if data is None:
        return api_error(message="Published examination not found for this student.", status_code=404)
    return api_success(data=data)


class ResultRuleConfigViewSet(viewsets.ModelViewSet):
    """Teacher-only CRUD for configurable absence and incomplete-marks result rules."""

    permission_classes = [IsTeacherUser]
    queryset = ResultRuleConfig.objects.all()
    serializer_class = ResultRuleConfigSerializer
    pagination_class = None

    def list(self, request, *args, **kwargs):
        return api_success(data=self.get_serializer(self.get_queryset(), many=True).data)

    def retrieve(self, request, *args, **kwargs):
        return api_success(data=self.get_serializer(self.get_object()).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            if serializer.validated_data.get("is_default"):
                ResultRuleConfig.objects.filter(is_default=True).update(is_default=False)
            instance = serializer.save()
        return api_success(
            data=self.get_serializer(instance).data,
            message="Result rule configuration saved.",
            status_code=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            if serializer.validated_data.get("is_default"):
                ResultRuleConfig.objects.filter(is_default=True).exclude(pk=instance.pk).update(
                    is_default=False
                )
            instance = serializer.save()
        return api_success(
            data=self.get_serializer(instance).data,
            message="Result rule configuration updated.",
        )
