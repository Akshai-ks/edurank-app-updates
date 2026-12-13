"""URL routes for activity_logs."""

from django.urls import path

from .views import activity_log_list

urlpatterns = [
    path("activity-logs/", activity_log_list, name="activity-log-list"),
]
