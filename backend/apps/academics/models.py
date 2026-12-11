"""Database models for academic structure: years, classes, divisions, subjects, and assignments."""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class AcademicYear(models.Model):
    """Represents a school academic year (e.g. 2025-2026) with a single active year constraint."""

    name = models.CharField(max_length=50, unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date", "-name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_active"],
                condition=Q(is_active=True),
                name="unique_active_academic_year",
            ),
        ]

    def clean(self):
        if self.end_date and self.start_date and self.end_date <= self.start_date:
            raise ValidationError({"end_date": "End date must be after start date."})
        if self.is_active:
            conflict = AcademicYear.objects.filter(is_active=True).exclude(pk=self.pk)
            if conflict.exists():
                raise ValidationError(
                    {
                        "is_active": "Another academic year is already active. "
                        "Use the activate action to switch active years."
                    }
                )

    def __str__(self):
        status = "Active" if self.is_active else "Inactive"
        return f"{self.name} ({status})"


class Class(models.Model):
    """Represents a school class/grade level (e.g. Class 11, Class 12)."""

    name = models.CharField(max_length=50, unique=True)
    display_order = models.PositiveIntegerField(default=0)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Class"
        verbose_name_plural = "Classes"
        ordering = ["display_order", "name"]

    def __str__(self):
        return self.name


class Division(models.Model):
    """Represents a division/section within a class (e.g. A, B, C, D, E, F)."""

    school_class = models.ForeignKey(
        Class,
        on_delete=models.CASCADE,
        related_name="divisions",
    )
    name = models.CharField(max_length=20)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["school_class__display_order", "school_class__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["school_class", "name"],
                name="unique_division_per_class",
            ),
        ]

    def __str__(self):
        return f"{self.school_class.name} - {self.name}"


class Subject(models.Model):
    """Reusable subject master table."""

    name = models.CharField(max_length=100)
    code = models.CharField(max_length=30, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "code"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class ClassSubject(models.Model):
    """Assigns a subject to a specific class and division for an academic year."""

    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="class_subjects",
    )
    school_class = models.ForeignKey(
        Class,
        on_delete=models.PROTECT,
        related_name="class_subjects",
    )
    division = models.ForeignKey(
        Division,
        on_delete=models.PROTECT,
        related_name="class_subjects",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="class_subjects",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = [
            "-academic_year__start_date",
            "school_class__display_order",
            "division__name",
            "subject__name",
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["academic_year", "school_class", "division", "subject"],
                name="unique_class_division_subject_per_year",
            ),
        ]

    def clean(self):
        if self.division_id and self.school_class_id:
            if self.division.school_class_id != self.school_class_id:
                raise ValidationError(
                    {"division": "Selected division does not belong to the selected class."}
                )

    def __str__(self):
        return (
            f"{self.academic_year.name} | {self.school_class.name} "
            f"{self.division.name} - {self.subject.name}"
        )
