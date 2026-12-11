"""Account profile models for Teacher and Student roles."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower

from apps.academics.models import AcademicYear, Class, Division


class TeacherProfile(models.Model):
    """Profile linked to an authorized Teacher user account."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="teacher_profile",
    )
    employee_id = models.CharField(max_length=50, unique=True, blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True)
    department = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        if self.user_id and hasattr(self.user, "student_profile"):
            raise ValidationError("A user cannot hold both Teacher and Student profiles.")

    def __str__(self):
        name = self.user.get_full_name() or self.user.username
        return f"Teacher: {name}"


class StudentProfile(models.Model):
    """Profile linked to a Student user account (username = register_number)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="student_profile",
    )
    register_number = models.CharField(max_length=50)
    school_class = models.ForeignKey(
        Class,
        on_delete=models.PROTECT,
        related_name="account_students",
    )
    division = models.ForeignKey(
        Division,
        on_delete=models.PROTECT,
        related_name="account_students",
    )
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="account_students",
        null=True,
        blank=True,
    )
    must_change_password = models.BooleanField(default=True)
    last_calendar_reveal_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("register_number"),
                "school_class",
                "division",
                name="unique_student_profile_reg_per_class_division",
            ),
        ]

    def clean(self):
        if self.user_id and hasattr(self.user, "teacher_profile"):
            raise ValidationError("A user cannot hold both Student and Teacher profiles.")
        if self.division_id and self.school_class_id:
            if self.division.school_class_id != self.school_class_id:
                raise ValidationError(
                    {"division": "Selected division does not belong to the selected class."}
                )

    def __str__(self):
        name = self.user.get_full_name() or self.register_number
        return f"{self.register_number} - {name}"
