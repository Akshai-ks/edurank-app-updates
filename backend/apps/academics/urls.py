"""URL routing for academics REST APIs."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AcademicYearViewSet,
    ClassSubjectViewSet,
    ClassViewSet,
    DivisionViewSet,
    SubjectViewSet,
)

router = DefaultRouter()
router.register(r"academic-years", AcademicYearViewSet, basename="academic-year")
router.register(r"classes", ClassViewSet, basename="class")
router.register(r"divisions", DivisionViewSet, basename="division")
router.register(r"subjects", SubjectViewSet, basename="subject")
router.register(r"class-subjects", ClassSubjectViewSet, basename="class-subject")

urlpatterns = [
    path("", include(router.urls)),
]
