"""URL routing for accounts authentication and profile endpoints."""

from django.urls import path

from .views import (
    auth_logout,
    auth_profile,
    change_password,
    login_options,
    mark_calendar_revealed,
    reset_password,
    reset_password_confirm,
    student_login,
    teacher_login,
    token_refresh,
)

urlpatterns = [
    path("login-options/", login_options, name="auth-login-options"),
    path("teacher/login/", teacher_login, name="auth-teacher-login"),
    path("student/login/", student_login, name="auth-student-login"),
    path("token/refresh/", token_refresh, name="auth-token-refresh"),
    path("student/calendar-reveal/", mark_calendar_revealed, name="student-calendar-reveal"),
    path("logout/", auth_logout, name="auth-logout"),
    path("change-password/", change_password, name="auth-change-password"),
    path("reset-password/", reset_password, name="auth-reset-password"),
    path("reset-password/confirm/", reset_password_confirm, name="auth-reset-password-confirm"),
    path("profile/", auth_profile, name="auth-profile"),
]
