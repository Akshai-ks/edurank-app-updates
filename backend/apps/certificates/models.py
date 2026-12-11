"""Database model for issued PDF certificates and mark sheets."""

from django.conf import settings
from django.db import models

from apps.academics.models import Division
from apps.examinations.models import Examination
from apps.students.models import Student


class Certificate(models.Model):
    """Represents an issued mark sheet / certificate for a published examination result."""

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="certificates",
    )
    examination = models.ForeignKey(
        Examination,
        on_delete=models.CASCADE,
        related_name="certificates",
    )
    division = models.ForeignKey(
        Division,
        on_delete=models.PROTECT,
        related_name="certificates",
    )
    certificate_number = models.CharField(max_length=80, unique=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_certificates",
    )
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issued_at", "student__register_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "examination"],
                name="unique_certificate_per_student_exam",
            ),
        ]

    def __str__(self):
        return f"{self.certificate_number} ({self.student.register_number})"
