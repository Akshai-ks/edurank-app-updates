"""Admin registrations for examination and grading models."""

from django.contrib import admin

from .models import Examination, ExaminationType, ExamSubject, GradeRule, GradingScale


@admin.register(ExaminationType)
class ExaminationTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_active")


@admin.register(GradingScale)
class GradingScaleAdmin(admin.ModelAdmin):
    list_display = ("name", "is_default", "is_active")


@admin.register(GradeRule)
class GradeRuleAdmin(admin.ModelAdmin):
    list_display = ("grading_scale", "grade_name", "min_percentage", "max_percentage")
    list_filter = ("grading_scale",)


@admin.register(Examination)
class ExaminationAdmin(admin.ModelAdmin):
    list_display = ("name", "academic_year", "school_class", "exam_type", "publication_status")
    list_filter = ("academic_year", "school_class", "exam_type", "publication_status")


@admin.register(ExamSubject)
class ExamSubjectAdmin(admin.ModelAdmin):
    list_display = ("examination", "class_subject", "max_marks", "pass_marks", "is_compulsory")
    list_filter = ("examination", "is_compulsory")
