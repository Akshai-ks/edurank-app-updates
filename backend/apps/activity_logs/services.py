"""Helper service for recording activity logs."""

from .models import ActivityLog


def log_activity(actor, action, description, metadata=None):
    """Create an ActivityLog entry for an auditable operation."""
    return ActivityLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        description=description,
        metadata=metadata or {},
    )
