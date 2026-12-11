"""URL routing for examination management and grading REST APIs."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ExaminationTypeViewSet,
    ExaminationViewSet,
    ExamSubjectViewSet,
    GradeRuleViewSet,
    GradingScaleViewSet,
)

router = DefaultRouter()
router.register(r"examination-types", ExaminationTypeViewSet, basename="examination-type")
router.register(r"grading-scales", GradingScaleViewSet, basename="grading-scale")
router.register(r"grade-rules", GradeRuleViewSet, basename="grade-rule")
router.register(r"examinations", ExaminationViewSet, basename="examination")
router.register(r"exam-subjects", ExamSubjectViewSet, basename="exam-subject")

urlpatterns = [
    path("", include(router.urls)),
]
