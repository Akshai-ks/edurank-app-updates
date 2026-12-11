"""Student and academic-year enrollment models."""

import uuid
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower

from apps.academics.models import AcademicYear, Class, Division
from apps.accounts.models import StudentProfile


def student_photo_upload_path(instance, filename):
    """Store student profile photos under media/student_photos/ with a unique suffix."""
    ext = Path(filename).suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        ext = ".jpg"
    return f"student_photos/student_{instance.id or 'new'}_{uuid.uuid4().hex[:10]}{ext}"


class Student(models.Model):
    """Core student record linked 1-to-1 with a StudentProfile login account."""

    GENDER_CHOICES = [
        ("male", "Male"),
        ("female", "Female"),
        ("other", "Other"),
    ]

    student_profile = models.OneToOneField(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="student_record",
    )
    full_name = models.CharField(max_length=150)
    register_number = models.CharField(max_length=50)
    school_class = models.ForeignKey(
        Class,
        on_delete=models.PROTECT,
        related_name="students",
    )
    division = models.ForeignKey(
        Division,
        on_delete=models.PROTECT,
        related_name="students",
    )
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="students",
    )
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, choices=GENDER_CHOICES, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    photo = models.ImageField(upload_to=student_photo_upload_path, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["school_class__display_order", "division__name", "register_number"]
        constraints = [
            models.UniqueConstraint(
                Lower("register_number"),
                "school_class",
                "division",
                name="unique_student_reg_per_class_division",
            ),
        ]

    def clean(self):
        if self.division_id and self.school_class_id:
            if self.division.school_class_id != self.school_class_id:
                raise ValidationError(
                    {"division": "Selected division does not belong to the selected class."}
                )

    def __str__(self):
        return f"{self.register_number} - {self.full_name}"


class StudentEnrollment(models.Model):
    """Preserves a student's class/division enrollment history across academic years."""

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="enrollments",
    )
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="enrollments",
    )
    school_class = models.ForeignKey(
        Class,
        on_delete=models.PROTECT,
        related_name="enrollments",
    )
    division = models.ForeignKey(
        Division,
        on_delete=models.PROTECT,
        related_name="enrollments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-academic_year__start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_year"],
                name="unique_student_enrollment_per_year",
            ),
        ]

    def __str__(self):
        return f"{self.student.register_number} | {self.academic_year.name} ({self.school_class.name} {self.division.name})"
