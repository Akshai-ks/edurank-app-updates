"""Database models for examinations, configurable exam types, exam subjects, and grading rules."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.academics.models import AcademicYear, Class, ClassSubject, Division


class ExaminationType(models.Model):
    """Configurable examination types (e.g., First Terminal, Annual Examination)."""

    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=50, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class GradingScale(models.Model):
    """Configurable grading scale supporting multiple school grading schemes."""

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "name"]

    def __str__(self):
        return self.name


class GradeRule(models.Model):
    """Percentage-based grade range within a GradingScale."""

    grading_scale = models.ForeignKey(
        GradingScale,
        on_delete=models.CASCADE,
        related_name="rules",
    )
    grade_name = models.CharField(max_length=20)
    min_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    max_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-min_percentage", "grade_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["grading_scale", "grade_name"],
                name="unique_grade_name_per_scale",
            ),
        ]

    def clean(self):
        if self.min_percentage is not None and self.max_percentage is not None:
            if self.min_percentage < 0 or self.max_percentage > 100:
                raise ValidationError("Percentages must be between 0 and 100.")
            if self.min_percentage > self.max_percentage:
                raise ValidationError("Minimum percentage cannot exceed maximum percentage.")

    def __str__(self):
        return f"{self.grading_scale.name}: {self.grade_name} ({self.min_percentage}%-{self.max_percentage}%)"


class Examination(models.Model):
    """Represents a scheduled examination for a class and applicable divisions."""

    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("ready", "Ready"),
        ("published", "Published"),
        ("unpublished", "Unpublished"),
    ]

    name = models.CharField(max_length=150)
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="examinations",
    )
    school_class = models.ForeignKey(
        Class,
        on_delete=models.PROTECT,
        related_name="examinations",
    )
    divisions = models.ManyToManyField(
        Division,
        related_name="examinations",
    )
    exam_type = models.ForeignKey(
        ExaminationType,
        on_delete=models.PROTECT,
        related_name="examinations",
    )
    grading_scale = models.ForeignKey(
        GradingScale,
        on_delete=models.PROTECT,
        related_name="examinations",
        null=True,
        blank=True,
    )
    start_date = models.DateField()
    end_date = models.DateField()
    publication_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="draft",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_examinations",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "academic_year", "school_class"],
                name="unique_examination_per_year_class",
            ),
        ]

    def clean(self):
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be earlier than start date."})

    def __str__(self):
        return f"{self.name} ({self.school_class.name} - {self.academic_year.name})"


class ExamSubject(models.Model):
    """Subject configuration for an examination using an existing ClassSubject assignment."""

    examination = models.ForeignKey(
        Examination,
        on_delete=models.CASCADE,
        related_name="exam_subjects",
    )
    class_subject = models.ForeignKey(
        ClassSubject,
        on_delete=models.PROTECT,
        related_name="exam_subjects",
    )
    max_marks = models.DecimalField(max_digits=7, decimal_places=2)
    pass_marks = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    is_compulsory = models.BooleanField(default=True)
    result_rules = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["class_subject__division__name", "class_subject__subject__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["examination", "class_subject"],
                name="unique_class_subject_per_examination",
            ),
        ]

    def clean(self):
        if self.max_marks is not None and self.max_marks <= 0:
            raise ValidationError({"max_marks": "Maximum marks must be greater than zero."})
        if self.pass_marks is not None:
            if self.pass_marks < 0:
                raise ValidationError({"pass_marks": "Pass marks cannot be negative."})
            if self.max_marks is not None and self.pass_marks > self.max_marks:
                raise ValidationError({"pass_marks": "Pass marks cannot exceed maximum marks."})

    def __str__(self):
        return f"{self.examination.name} | {self.class_subject.division.name} - {self.class_subject.subject.name} (Max: {self.max_marks})"
