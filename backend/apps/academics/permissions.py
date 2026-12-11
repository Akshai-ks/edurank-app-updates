"""Permissions for the academics module."""

from apps.accounts.permissions import IsTeacherUser


class AcademicAccessPermission(IsTeacherUser):
    """Restrict academic structure management endpoints to authenticated teachers."""
