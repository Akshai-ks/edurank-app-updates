"""Teacher Dashboard summary endpoint backed by real database queries."""

from django.apps import apps
from django.db.models import Count, Q
from rest_framework.decorators import api_view, permission_classes

from apps.academics.models import AcademicYear, Class, Division, Subject
from apps.accounts.permissions import IsTeacherUser
from apps.accounts.serializers import build_user_payload
from school_result_system.responses import api_error, api_success


def _safe_model(app_label, model_name):
    try:
        return apps.get_model(app_label, model_name)
    except LookupError:
        return None


@api_view(["GET"])
@permission_classes([IsTeacherUser])
def teacher_dashboard(request):
    """Return real database counts and recent items for the Teacher Dashboard."""
    search = request.query_params.get("search", "").strip().lower()

    active_year = AcademicYear.objects.filter(is_active=True).first()
    total_classes = Class.objects.filter(is_active=True).count()
    total_divisions = Division.objects.filter(is_active=True, school_class__is_active=True).count()
    total_subjects = Subject.objects.filter(is_active=True).count()

    # Prefer dedicated Student model if implemented, otherwise fall back to StudentProfile
    student_model = _safe_model("students", "Student") or _safe_model("accounts", "StudentProfile")
    total_students = student_model.objects.filter(is_active=True).count() if student_model else 0

    exam_model = _safe_model("examinations", "Examination")
    total_examinations = exam_model.objects.count() if exam_model else 0

    result_pub_model = _safe_model("results", "ResultPublication")
    if result_pub_model:
        pub_counts = result_pub_model.objects.aggregate(
            published=Count("id", filter=Q(status="published")),
            draft=Count("id", filter=~Q(status="published")),
        )
        published_results = pub_counts["published"] or 0
        draft_results = pub_counts["draft"] or 0
    else:
        published_results = 0
        draft_results = 0

    recent_activities = []
    activity_model = _safe_model("activity_logs", "ActivityLog")
    if activity_model:
        qs = activity_model.objects.order_by("-created_at").values("id", "action", "description", "created_at")[:10]
        for item in qs:
            text = f"{item.get('action', '')} {item.get('description', '')}".strip()
            if not search or search in text.lower():
                recent_activities.append(
                    {
                        "id": item["id"],
                        "action": item.get("action", ""),
                        "description": item.get("description", ""),
                        "created_at": item["created_at"].isoformat() if item.get("created_at") else None,
                    }
                )

    recent_announcements = []
    notification_model = _safe_model("notifications", "Notification")
    if notification_model:
        qs = notification_model.objects.order_by("-created_at").values("id", "title", "message", "created_at")[:10]
        for item in qs:
            title = item.get("title", "")
            message = item.get("message", "")
            if not search or search in f"{title} {message}".lower():
                recent_announcements.append(
                    {
                        "id": item["id"],
                        "title": title,
                        "message": message,
                        "created_at": item["created_at"].isoformat() if item.get("created_at") else None,
                    }
                )

    return api_success(
        data={
            "teacher": build_user_payload(request.user),
            "active_academic_year": (
                {
                    "id": active_year.id,
                    "name": active_year.name,
                    "start_date": active_year.start_date.isoformat(),
                    "end_date": active_year.end_date.isoformat(),
                }
                if active_year
                else None
            ),
            "stats": {
                "total_students": total_students,
                "total_classes": total_classes,
                "total_divisions": total_divisions,
                "total_subjects": total_subjects,
                "total_examinations": total_examinations,
                "published_results": published_results,
                "draft_results": draft_results,
            },
            "recent_activities": recent_activities,
            "recent_announcements": recent_announcements,
        }
    )


@api_view(["GET"])
@permission_classes([IsTeacherUser])
def teacher_class_dashboard(request):
    """Return summary data for a selected Class and Division dashboard."""
    class_id = request.query_params.get("school_class")
    div_id = request.query_params.get("division")
    if not class_id or not div_id:
        return api_error(message="Both 'school_class' and 'division' are required.", status_code=400)

    school_class = Class.objects.filter(pk=class_id, is_active=True).first()
    division = Division.objects.filter(pk=div_id, school_class_id=class_id, is_active=True).first()
    if not school_class or not division:
        return api_error(message="Selected class or division not found.", status_code=404)

    active_year = AcademicYear.objects.filter(is_active=True).first()
    student_model = _safe_model("students", "Student")
    student_count = 0
    if student_model:
        qs = student_model.objects.filter(
            school_class=school_class,
            division=division,
            is_active=True,
        )
        if active_year:
            qs = qs.filter(academic_year=active_year)
        student_count = qs.count()

    return api_success(
        data={
            "teacher": build_user_payload(request.user),
            "school_class": {"id": school_class.id, "name": school_class.name},
            "division": {"id": division.id, "name": division.name},
            "active_academic_year": (
                {"id": active_year.id, "name": active_year.name} if active_year else None
            ),
            "student_count": student_count,
        }
    )
