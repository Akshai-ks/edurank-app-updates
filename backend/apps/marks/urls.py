"""URL routing for marks management REST APIs."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import MarkViewSet

router = DefaultRouter()
router.register(r"marks", MarkViewSet, basename="mark")

urlpatterns = [
    path("", include(router.urls)),
]
