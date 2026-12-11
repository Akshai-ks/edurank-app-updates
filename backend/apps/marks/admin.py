"""Admin registration for Mark model."""

from django.contrib import admin

from .models import Mark


@admin.register(Mark)
class MarkAdmin(admin.ModelAdmin):
    list_display = ("student", "exam_subject", "status", "marks_obtained", "updated_at")
    list_filter = ("status", "exam_subject__examination")
    search_fields = ("student__register_number", "student__full_name")
