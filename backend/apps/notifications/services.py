"""Notification targeting and delivery services."""

from django.db import transaction

from apps.accounts.models import TeacherProfile
from apps.students.models import Student

from .models import Notification, NotificationRecipient, TeacherNotificationRecipient


@transaction.atomic
def create_notification_for_audience(
    *,
    title,
    message,
    target_type="all",
    target_class=None,
    target_division=None,
    target_student=None,
    target_teacher=None,
    notification_type="announcement",
    created_by=None,
    expires_at=None,
    include_teachers=False,
):
    """Create a Notification and bulk-deliver recipient rows to the resolved student/teacher audience."""
    notification = Notification.objects.create(
        title=title.strip(),
        message=message.strip(),
        target_type=target_type,
        target_class=target_class,
        target_division=target_division,
        target_student=target_student,
        target_teacher=target_teacher,
        notification_type=notification_type,
        created_by=created_by if getattr(created_by, "is_authenticated", False) else None,
        expires_at=expires_at,
    )

    students = Student.objects.none()
    teachers = TeacherProfile.objects.none()

    if target_type == "all":
        students = Student.objects.filter(is_active=True)
        if include_teachers or getattr(created_by, "is_staff", False) or notification_type in (
            "principal_announcement",
            "academic_instruction",
            "marks_instruction",
        ):
            teachers = TeacherProfile.objects.filter(is_active=True)
    elif target_type == "class" and target_class is not None:
        students = Student.objects.filter(school_class=target_class, is_active=True)
    elif target_type == "division" and target_division is not None:
        students = Student.objects.filter(division=target_division, is_active=True)
        if target_class is not None:
            students = students.filter(school_class=target_class)
    elif target_type == "student" and target_student is not None:
        students = Student.objects.filter(pk=target_student.pk)
    elif target_type == "all_teachers":
        teachers = TeacherProfile.objects.filter(is_active=True)
    elif target_type == "teacher" and target_teacher is not None:
        teachers = TeacherProfile.objects.filter(pk=target_teacher.pk, is_active=True)

    student_recipients = [
        NotificationRecipient(notification=notification, student=stu)
        for stu in students
    ]
    if student_recipients:
        NotificationRecipient.objects.bulk_create(student_recipients, ignore_conflicts=True)

    teacher_recipients = [
        TeacherNotificationRecipient(notification=notification, teacher=t)
        for t in teachers
    ]
    if teacher_recipients:
        TeacherNotificationRecipient.objects.bulk_create(teacher_recipients, ignore_conflicts=True)

    return notification, len(student_recipients) + len(teacher_recipients)
