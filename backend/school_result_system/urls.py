"""Root URL configuration for school_result_system."""

import logging

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.db import connection
from django.urls import include, path
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from .dashboard_views import teacher_class_dashboard, teacher_dashboard
from .responses import api_error, api_success

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([AllowAny])
def api_root(request):
    """Root endpoint directing callers to the REST API and separated frontend."""
    return api_success(
        data={
            "service": "school_result_system",
            "health": "/api/health/",
            "admin": "/admin/",
            "frontend_dev_url": "http://127.0.0.1:5500/",
        },
        message="School Result Management System Backend API. Open the separated frontend at http://127.0.0.1:5500/.",
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """Return application and database health status."""
    try:
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        db_status = "connected"
    except Exception as exc:
        logger.warning("Health check database connection failed: %s", exc)
        return api_error(
            message="Database connection failed.",
            errors={"database": str(exc)},
            status_code=503,
            code="database_unavailable",
        )

    local_apps = [app for app in settings.INSTALLED_APPS if app.startswith("apps.")]
    return api_success(
        data={
            "status": "ok",
            "service": "school_result_system",
            "database": db_status,
            "registered_apps": local_apps,
            "timestamp": timezone.now().isoformat(),
        },
        message="School Result Management System API is running.",
    )


urlpatterns = [
    path("", api_root, name="api-root"),
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="api-health"),
    path("api/teacher/dashboard/", teacher_dashboard, name="teacher-dashboard"),
    path("api/teacher/class-dashboard/", teacher_class_dashboard, name="teacher-class-dashboard"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/", include("apps.academics.urls")),
    path("api/", include("apps.students.urls")),
    path("api/", include("apps.examinations.urls")),
    path("api/", include("apps.marks.urls")),
    path("api/", include("apps.results.urls")),
    path("api/", include("apps.certificates.urls")),
    path("api/", include("apps.notifications.urls")),
    path("api/", include("apps.activity_logs.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
