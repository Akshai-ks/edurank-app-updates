"""Admin registrations for result rules and publications."""

from django.contrib import admin

from .models import ResultPublication, ResultRuleConfig


@admin.register(ResultRuleConfig)
class ResultRuleConfigAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "is_default",
        "include_absent_in_max_marks",
        "absent_fails_subject",
        "allow_publish_with_incomplete",
    )


@admin.register(ResultPublication)
class ResultPublicationAdmin(admin.ModelAdmin):
    list_display = ("examination", "division", "status", "published_at")
    list_filter = ("status",)
