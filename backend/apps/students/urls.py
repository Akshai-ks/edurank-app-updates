"""URL routing for student management REST APIs."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import StudentViewSet, student_me, student_me_photo

router = DefaultRouter()
router.register(r"students", StudentViewSet, basename="student")

urlpatterns = [
    path("students/me/photo/", student_me_photo, name="student-me-photo"),
    path("students/me/", student_me, name="student-me"),
    path("", include(router.urls)),
]
