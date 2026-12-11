"""Database models for targeted school notifications and student read tracking."""

from django.conf import settings
from django.db import models

from apps.academics.models import Class, Division
from apps.accounts.models import TeacherProfile
from apps.students.models import Student


class Notification(models.Model):
    """Represents a school announcement or automatic academic notification."""

    TARGET_CHOICES = [
        ("all", "All Students"),
        ("class", "Class"),
        ("division", "Division"),
        ("student", "Individual Student"),
        ("all_teachers", "All Teachers"),
        ("teacher", "Individual Teacher"),
    ]

    TYPE_CHOICES = [
        ("announcement", "School Announcement"),
        ("principal_announcement", "Principal Announcement"),
        ("academic_instruction", "Academic Instruction"),
        ("marks_instruction", "Marks Submission Instruction"),
        ("assignment_change", "Class / Subject Assignment Change"),
        ("result_published", "Result Published"),
        ("result_republished", "Result Republished"),
        ("certificate_available", "Certificate Available"),
    ]

    title = models.CharField(max_length=200)
    message = models.TextField()
    target_type = models.CharField(max_length=30, choices=TARGET_CHOICES, default="all")
    target_class = models.ForeignKey(
        Class,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    target_division = models.ForeignKey(
        Division,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    target_student = models.ForeignKey(
        Student,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="targeted_notifications",
    )
    target_teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="targeted_notifications",
    )
    notification_type = models.CharField(max_length=30, choices=TYPE_CHOICES, default="announcement")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_notifications",
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.target_type})"


class NotificationRecipient(models.Model):
    """Tracks per-student delivery and read/unread status for a Notification."""

    notification = models.ForeignKey(
        Notification,
        on_delete=models.CASCADE,
        related_name="recipients",
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-notification__created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "student"],
                name="unique_notification_per_student",
            ),
        ]

    def __str__(self):
        return f"{self.student.register_number} -> {self.notification.title}"


class TeacherNotificationRecipient(models.Model):
    """Tracks per-teacher delivery and read/unread status for a Notification."""

    notification = models.ForeignKey(
        Notification,
        on_delete=models.CASCADE,
        related_name="teacher_recipients",
    )
    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-notification__created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "teacher"],
                name="unique_notification_per_teacher",
            ),
        ]

    def __str__(self):
        return f"{self.teacher} -> {self.notification.title}"
