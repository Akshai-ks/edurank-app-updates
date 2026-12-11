"""Role-based DRF permission classes."""

from rest_framework.permissions import BasePermission


class IsTeacherUser(BasePermission):
    """Allow access only to authenticated users with an active TeacherProfile."""

    message = "Teacher authentication is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and hasattr(user, "teacher_profile")
            and user.teacher_profile.is_active
        )


class IsStudentUser(BasePermission):
    """Allow access only to authenticated users with an active StudentProfile."""

    message = "Student authentication is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and hasattr(user, "student_profile")
            and user.student_profile.is_active
        )
