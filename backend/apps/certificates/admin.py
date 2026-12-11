"""Admin registration for Certificate."""

from django.contrib import admin

from .models import Certificate


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ("certificate_number", "student", "examination", "division", "issued_at")
    list_filter = ("examination", "division")
    search_fields = ("certificate_number", "student__register_number", "student__full_name")
