"""Reusable academic query and synchronization services for downstream modules."""

from django.db import transaction
from django.db.models.deletion import ProtectedError

from .models import AcademicYear, ClassSubject


def get_active_academic_year():
    """Return the currently active AcademicYear or None."""
    return AcademicYear.objects.filter(is_active=True).first()


def get_assigned_class_subjects(
    *,
    school_class,
    division,
    academic_year=None,
    active_only=True,
):
    """
    Canonical helper returning ClassSubject queryset for a specific class, division, and year.
    Reused by Examinations, Marks, Results, and Certificates.
    """
    year = academic_year or get_active_academic_year()
    if year is None:
        return ClassSubject.objects.none()

    qs = ClassSubject.objects.select_related(
        "academic_year",
        "school_class",
        "division",
        "subject",
    ).filter(
        academic_year=year,
        school_class=school_class,
        division=division,
    )
    if active_only:
        qs = qs.filter(is_active=True, subject__is_active=True)
    return qs.order_by("subject__name")


@transaction.atomic
def sync_division_subjects(*, academic_year, school_class, division, subjects):
    """
    Synchronize the exact subject combination for a class and division in an academic year.
    - Creates missing ClassSubject records.
    - Re-activates existing disabled records if selected.
    - Deletes unselected records (or disables them if referenced by downstream records).
    """
    selected_ids = {s.id for s in subjects}
    existing = list(
        ClassSubject.objects.filter(
            academic_year=academic_year,
            school_class=school_class,
            division=division,
        ).select_related("subject")
    )
    existing_by_subject = {cs.subject_id: cs for cs in existing}

    # Add or re-activate selected subjects
    for subj in subjects:
        if subj.id in existing_by_subject:
            cs = existing_by_subject[subj.id]
            if not cs.is_active:
                cs.is_active = True
                cs.save(update_fields=["is_active", "updated_at"])
        else:
            ClassSubject.objects.create(
                academic_year=academic_year,
                school_class=school_class,
                division=division,
                subject=subj,
                is_active=True,
            )

    # Remove or disable unselected subjects
    for cs in existing:
        if cs.subject_id not in selected_ids:
            try:
                cs.delete()
            except ProtectedError:
                if cs.is_active:
                    cs.is_active = False
                    cs.save(update_fields=["is_active", "updated_at"])

    return get_assigned_class_subjects(
        school_class=school_class,
        division=division,
        academic_year=academic_year,
        active_only=False,
    )
