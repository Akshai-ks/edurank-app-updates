"""Admin registrations for Teacher and Student profiles."""

from django.contrib import admin

from .models import StudentProfile, TeacherProfile


@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "employee_id", "department", "is_active")
    list_filter = ("is_active", "department")
    search_fields = ("user__username", "user__first_name", "user__last_name", "employee_id")


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("register_number", "user", "school_class", "division", "must_change_password", "is_active")
    list_filter = ("school_class", "division", "must_change_password", "is_active")
    search_fields = ("register_number", "user__first_name", "user__last_name")
