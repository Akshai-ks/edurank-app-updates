"""Business services for student creation, updates, enrollment history, and permanent deletion."""

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import transaction

from apps.accounts.models import StudentProfile
from apps.accounts.services import build_student_username, create_student_account
from apps.activity_logs.services import log_activity

from .models import Student, StudentEnrollment

User = get_user_model()


def _split_full_name(full_name):
    parts = full_name.strip().split(None, 1)
    first_name = parts[0] if parts else ""
    last_name = parts[1] if len(parts) > 1 else ""
    return first_name, last_name


@transaction.atomic
def create_student_record(
    *,
    full_name,
    register_number,
    school_class,
    division,
    academic_year,
    date_of_birth=None,
    gender="",
    phone="",
    email="",
    actor=None,
    log=True,
):
    """Create a Student record, linked User/StudentProfile, and StudentEnrollment atomically."""
    first_name, last_name = _split_full_name(full_name)
    _, student_profile, _ = create_student_account(
        register_number=register_number,
        school_class=school_class,
        division=division,
        first_name=first_name,
        last_name=last_name,
        email=email or "",
        academic_year=academic_year,
    )

    student = Student.objects.create(
        student_profile=student_profile,
        full_name=full_name.strip(),
        register_number=register_number.strip(),
        school_class=school_class,
        division=division,
        academic_year=academic_year,
        date_of_birth=date_of_birth,
        gender=gender or "",
        phone=(phone or "").strip(),
        email=(email or "").strip(),
    )

    StudentEnrollment.objects.update_or_create(
        student=student,
        academic_year=academic_year,
        defaults={"school_class": school_class, "division": division},
    )

    if log:
        log_activity(
            actor=actor,
            action="student_created",
            description=f"Created student record in {school_class.name} {division.name}.",
            metadata={
                "school_class": school_class.name,
                "division": division.name,
                "academic_year": academic_year.name,
            },
        )
    return student


@transaction.atomic
def update_student_record(student, validated_data, actor=None):
    """Update Student and safely sync linked StudentProfile, User, and Enrollment history."""
    for attr in (
        "full_name",
        "register_number",
        "school_class",
        "division",
        "academic_year",
        "date_of_birth",
        "gender",
        "phone",
        "email",
        "is_active",
    ):
        if attr in validated_data:
            val = validated_data[attr]
            if isinstance(val, str):
                val = val.strip()
            setattr(student, attr, val)

    student.save()

    # Sync linked StudentProfile and User without losing academic history
    profile = student.student_profile
    profile.register_number = student.register_number
    profile.school_class = student.school_class
    profile.division = student.division
    profile.academic_year = student.academic_year
    profile.is_active = student.is_active
    profile.save(
        update_fields=[
            "register_number",
            "school_class",
            "division",
            "academic_year",
            "is_active",
            "updated_at",
        ]
    )

    user = profile.user
    first_name, last_name = _split_full_name(student.full_name)
    user.username = build_student_username(
        student.school_class_id,
        student.division_id,
        student.register_number,
        exclude_user_id=user.pk,
    )
    user.first_name = first_name
    user.last_name = last_name
    user.email = student.email
    user.is_active = student.is_active
    user.save(update_fields=["username", "first_name", "last_name", "email", "is_active"])

    StudentEnrollment.objects.update_or_create(
        student=student,
        academic_year=student.academic_year,
        defaults={"school_class": student.school_class, "division": student.division},
    )

    log_activity(
        actor=actor,
        action="student_updated",
        description=f"Updated student record in {student.school_class.name} {student.division.name}.",
        metadata={"student_id": student.id},
    )
    return student


@transaction.atomic
def permanently_delete_students(queryset, *, actor, action, description_prefix, metadata=None):
    """
    Permanently delete students and their exclusive User/StudentProfile/Token accounts
    (plus cascading marks, enrollments, certificates, notification recipients, targeted notifications,
    and uploaded photo files).
    Records the deletion in ActivityLog without retaining deleted personal information.
    """
    students = list(
        queryset.select_related("student_profile", "student_profile__user")
    )
    deleted_count = len(students)
    if deleted_count == 0:
        return 0

    student_ids = [s.id for s in students]
    profile_ids = [s.student_profile_id for s in students if s.student_profile_id]
    user_ids = [
        s.student_profile.user_id
        for s in students
        if s.student_profile_id and s.student_profile.user_id
    ]
    photo_files = [
        (s.photo.name, s.photo.storage)
        for s in students
        if getattr(s, "photo", None) and s.photo.name
    ]

    # Remove student-targeted notifications (target_student has on_delete=SET_NULL)
    try:
        Notification = apps.get_model("notifications", "Notification")
        Notification.objects.filter(
            target_type="student",
            target_student_id__in=student_ids,
        ).delete()
    except LookupError:
        pass

    # Delete Student rows first (cascades to StudentEnrollment, Mark, Certificate, NotificationRecipient)
    Student.objects.filter(id__in=student_ids).delete()

    # Delete StudentProfile rows that now belong exclusively to the deleted students
    if profile_ids:
        StudentProfile.objects.filter(
            id__in=profile_ids,
            student_record__isnull=True,
        ).delete()

    # Delete User accounts exclusively owned by those students (never touch teachers/staff/superusers)
    if user_ids:
        User.objects.filter(
            id__in=user_ids,
            teacher_profile__isnull=True,
            student_profile__isnull=True,
            is_staff=False,
            is_superuser=False,
        ).delete()

    def _cleanup_photos():
        for name, storage in photo_files:
            try:
                if name and storage.exists(name):
                    storage.delete(name)
            except Exception:
                pass

    if photo_files:
        transaction.on_commit(_cleanup_photos)

    log_activity(
        actor=actor,
        action=action,
        description=f"{description_prefix} ({deleted_count} student(s) permanently deleted).",
        metadata={**(metadata or {}), "deleted_count": deleted_count},
    )
    return deleted_count
