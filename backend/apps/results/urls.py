"""URL routing for results calculation, publication, and student portal APIs."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ResultRuleConfigViewSet,
    publish_results,
    student_dashboard,
    student_my_performance,
    student_my_results,
    student_my_subjects,
    teacher_results_preview,
    unpublish_results,
)

router = DefaultRouter()
router.register(r"result-rules", ResultRuleConfigViewSet, basename="result-rule")

urlpatterns = [
    path("results/", teacher_results_preview, name="teacher-results-preview"),
    path("results/publish/", publish_results, name="results-publish"),
    path("results/unpublish/", unpublish_results, name="results-unpublish"),
    path("results/my-subjects/", student_my_subjects, name="student-my-subjects"),
    path("results/my-results/", student_my_results, name="student-my-results"),
    path("results/my-performance/", student_my_performance, name="student-my-performance"),
    path("student/dashboard/", student_dashboard, name="student-dashboard"),
    path("", include(router.urls)),
]
