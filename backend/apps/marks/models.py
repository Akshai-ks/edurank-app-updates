"""Database model for student examination marks supporting numeric, zero, absent, and blank states."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.examinations.models import ExamSubject
from apps.students.models import Student


class Mark(models.Model):
    """
    Stores a student's mark for a specific ExamSubject.
    Distinguishes:
    - Numeric (> 0): status='entered', marks_obtained > 0
    - Zero (0): status='entered', marks_obtained = 0
    - Absent (AB): status='absent', marks_obtained = None
    - Blank (not entered): status='blank', marks_obtained = None
    """

    STATUS_CHOICES = [
        ("entered", "Entered"),
        ("absent", "Absent"),
        ("blank", "Blank"),
    ]

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="marks",
    )
    exam_subject = models.ForeignKey(
        ExamSubject,
        on_delete=models.CASCADE,
        related_name="marks",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="blank")
    marks_obtained = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="entered_marks",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["student__register_number", "exam_subject__class_subject__subject__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "exam_subject"],
                name="unique_mark_per_student_exam_subject",
            ),
        ]

    @property
    def display_value(self):
        if self.status == "absent":
            return "AB"
        if self.status == "blank" or self.marks_obtained is None:
            return ""
        # Format cleanly without trailing .00 for whole numbers
        val = self.marks_obtained
        return str(int(val)) if val == val.to_integral_value() else str(val.normalize())

    def clean(self):
        if self.status == "entered":
            if self.marks_obtained is None:
                raise ValidationError({"marks_obtained": "Marks obtained is required when status is entered."})
            if self.marks_obtained < 0:
                raise ValidationError({"marks_obtained": "Marks cannot be negative."})
            if self.exam_subject_id and self.marks_obtained > self.exam_subject.max_marks:
                raise ValidationError(
                    {"marks_obtained": f"Marks cannot exceed maximum marks ({self.exam_subject.max_marks})."}
                )
        else:
            if self.marks_obtained is not None:
                raise ValidationError({"marks_obtained": "Marks must be null when status is absent or blank."})

    def __str__(self):
        return f"{self.student.register_number} | {self.exam_subject.class_subject.subject.code}: {self.display_value or 'BLANK'}"
