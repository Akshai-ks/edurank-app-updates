"""Database models for configurable result rules and result publication state."""

from django.conf import settings
from django.db import models

from apps.academics.models import Division
from apps.examinations.models import Examination


class ResultRuleConfig(models.Model):
    """Configurable school-level rules for absence and missing-marks handling."""

    name = models.CharField(max_length=100, unique=True)
    is_default = models.BooleanField(default=True)
    include_absent_in_max_marks = models.BooleanField(default=True)
    absent_fails_subject = models.BooleanField(default=True)
    allow_publish_with_incomplete = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "name"]

    def __str__(self):
        return self.name


class ResultPublication(models.Model):
    """Tracks publication status for an Examination and Division."""

    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("ready", "Ready"),
        ("published", "Published"),
        ("unpublished", "Unpublished"),
    ]

    examination = models.ForeignKey(
        Examination,
        on_delete=models.CASCADE,
        related_name="publications",
    )
    division = models.ForeignKey(
        Division,
        on_delete=models.CASCADE,
        related_name="result_publications",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="published_results",
    )
    published_at = models.DateTimeField(null=True, blank=True)
    unpublished_at = models.DateTimeField(null=True, blank=True)
    needs_republication = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["examination", "division"],
                name="unique_publication_per_exam_division",
            ),
        ]

    def __str__(self):
        return f"{self.examination.name} | {self.division.name} ({self.status})"
