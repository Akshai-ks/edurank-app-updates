"""Admin registrations for Student and StudentEnrollment models."""

from django.contrib import admin

from .models import Student, StudentEnrollment


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("register_number", "full_name", "school_class", "division", "academic_year", "is_active")
    list_filter = ("academic_year", "school_class", "division", "is_active")
    search_fields = ("register_number", "full_name")


@admin.register(StudentEnrollment)
class StudentEnrollmentAdmin(admin.ModelAdmin):
    list_display = ("student", "academic_year", "school_class", "division")
    list_filter = ("academic_year", "school_class", "division")
