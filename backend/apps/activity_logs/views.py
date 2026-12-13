"""Teacher-only API views for viewing audit activity logs."""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes

from apps.accounts.permissions import IsTeacherUser
from school_result_system.responses import api_success

from .models import ActivityLog


@api_view(["GET"])
@permission_classes([IsTeacherUser])
def activity_log_list(request):
    """Return recent audit activity logs for authorised teachers."""
    action = (request.query_params.get("action") or "").strip()
    try:
        limit = min(max(int(request.query_params.get("limit", 30)), 1), 100)
    except (TypeError, ValueError):
        limit = 30

    qs = ActivityLog.objects.select_related("actor").all()
    if action:
        qs = qs.filter(action__iexact=action)

    logs = [
        {
            "id": log.id,
            "action": log.action,
            "description": log.description,
            "metadata": log.metadata or {},
            "actor_username": log.actor.username if log.actor else "System",
            "actor_name": (
                f"{log.actor.first_name} {log.actor.last_name}".strip() or log.actor.username
                if log.actor
                else "System"
            ),
            "created_at": log.created_at.isoformat(),
        }
        for log in qs[:limit]
    ]
    return api_success(
        data={"count": len(logs), "logs": logs},
        message="Activity logs retrieved successfully.",
        status_code=status.HTTP_200_OK,
    )
