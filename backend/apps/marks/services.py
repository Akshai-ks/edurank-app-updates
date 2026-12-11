"""Shared mark parsing, validation, and atomic persistence services."""

import re
from decimal import Decimal, InvalidOperation

from django.apps import apps
from django.db import transaction
from django.utils import timezone

from apps.academics.models import ClassSubject, Subject
from apps.academics.services import get_active_academic_year, get_assigned_class_subjects
from apps.activity_logs.services import log_activity
from apps.examinations.models import Examination, ExaminationType, ExamSubject, GradingScale

from .models import Mark


def parse_mark_input(raw_value, max_marks):
    """
    Parse a raw mark entry into (status, marks_obtained, error_message).
    Distinguishes:
    - Blank (None / empty string) -> ('blank', None, None)
    - 'AB' / 'Absent' -> ('absent', None, None)
    - 0 -> ('entered', Decimal('0'), None)
    - Numeric > 0 -> ('entered', Decimal(...), None)
    """
    if raw_value is None:
        return "blank", None, None

    if isinstance(raw_value, bool):
        return None, None, "Boolean value is not a valid mark."

    text = str(raw_value).strip()
    if text == "":
        return "blank", None, None

    if text.upper() in ("AB", "ABSENT"):
        return "absent", None, None

    try:
        val = Decimal(text)
    except (InvalidOperation, ValueError):
        return None, None, f"Invalid mark value '{text}'. Enter a number, 0, AB, or leave blank."

    if not val.is_finite():
        return None, None, f"Invalid numeric mark '{text}'."

    if val < 0:
        return None, None, f"Marks ({val}) cannot be negative."

    if val > max_marks:
        return None, None, f"Marks ({val}) cannot exceed maximum marks ({max_marks})."

    return "entered", val, None


@transaction.atomic
def save_marks_batch(entries, *, actor=None, action="marks_updated", description="Saved examination marks"):
    """
    Atomically create or update Mark records.
    `entries` is a list of dicts: {student, exam_subject, status, marks_obtained}.
    """
    saved = []
    for item in entries:
        mark, _ = Mark.objects.update_or_create(
            student=item["student"],
            exam_subject=item["exam_subject"],
            defaults={
                "status": item["status"],
                "marks_obtained": item["marks_obtained"],
                "entered_by": actor if getattr(actor, "is_authenticated", False) else None,
            },
        )
        saved.append(mark)

    # Flag any published ResultPublication affected by this mark update
    try:
        ResultPublication = apps.get_model("results", "ResultPublication")
        affected_pairs = {
            (m.exam_subject.examination_id, m.exam_subject.class_subject.division_id)
            for m in saved
        }
        for exam_id, div_id in affected_pairs:
            ResultPublication.objects.filter(
                examination_id=exam_id,
                division_id=div_id,
                status="published",
            ).update(needs_republication=True)
    except LookupError:
        pass

    log_activity(
        actor=actor,
        action=action,
        description=f"{description} ({len(saved)} entries).",
        metadata={"entries_count": len(saved)},
    )
    return saved


@transaction.atomic
def resolve_division_exam_subjects(*, school_class, division, examination=None, actor=None):
    """
    Resolve the active Examination and configured ExamSubject list for a specific
    (school_class, division) without requiring the teacher to pick an examination.
    Ensures every active ClassSubject assigned to the division has an ExamSubject.
    """
    if examination is not None:
        academic_year = examination.academic_year
        if not examination.divisions.filter(pk=division.id).exists():
            raise ValueError(f"Division {division.name} is not part of {examination.name}.")
    else:
        academic_year = get_active_academic_year()
        if not academic_year:
            raise ValueError("No active academic year is configured.")

        examination = (
            Examination.objects.select_related("academic_year", "school_class")
            .filter(academic_year=academic_year, school_class=school_class, divisions=division)
            .order_by("-start_date", "-id")
            .first()
        )
        if examination is None:
            examination = (
                Examination.objects.select_related("academic_year", "school_class")
                .filter(academic_year=academic_year, school_class=school_class)
                .order_by("-start_date", "-id")
                .first()
            )
            if examination is None:
                exam_type = ExaminationType.objects.filter(is_active=True).order_by("id").first()
                if exam_type is None:
                    exam_type, _ = ExaminationType.objects.get_or_create(
                        code="TERM",
                        defaults={"name": "Terminal Examination", "is_active": True},
                    )
                grading_scale = (
                    GradingScale.objects.filter(is_default=True, is_active=True).first()
                    or GradingScale.objects.filter(is_active=True).first()
                )
                examination = Examination.objects.create(
                    name=f"{school_class.name} Assessment ({academic_year.name})",
                    academic_year=academic_year,
                    school_class=school_class,
                    exam_type=exam_type,
                    grading_scale=grading_scale,
                    start_date=academic_year.start_date,
                    end_date=academic_year.end_date,
                    created_by=actor if getattr(actor, "is_authenticated", False) else None,
                )
            examination.divisions.add(division)

    class_subjects = list(
        get_assigned_class_subjects(
            school_class=school_class,
            division=division,
            academic_year=academic_year,
            active_only=True,
        )
        .select_related("subject")
        .order_by("subject__name")
    )

    for cs in class_subjects:
        ExamSubject.objects.get_or_create(
            examination=examination,
            class_subject=cs,
            defaults={"max_marks": Decimal("100.00"), "pass_marks": Decimal("35.00")},
        )

    exam_subjects = list(
        ExamSubject.objects.select_related("class_subject__subject", "class_subject__division")
        .filter(
            examination=examination,
            class_subject__division=division,
            class_subject__is_active=True,
        )
        .order_by("class_subject__subject__name")
    )
    return examination, exam_subjects


@transaction.atomic
def resolve_or_create_dynamic_exam_subject(
    *,
    school_class,
    division,
    examination,
    subject_name,
    max_marks,
):
    """
    Resolve or create Subject, ClassSubject, and ExamSubject dynamically from
    an Excel column header or direct manual entry without requiring pre-configuration.
    """
    clean_name = " ".join(str(subject_name or "").strip().split())
    if not clean_name:
        raise ValueError("Subject name is required.")

    max_val = Decimal(str(max_marks))
    if not max_val.is_finite() or max_val <= 0:
        raise ValueError(f"Maximum marks for '{clean_name}' must be a positive number.")

    pass_marks = (max_val * Decimal("0.35")).quantize(Decimal("0.01"))

    # 1. Prefer an ExamSubject already configured in this (examination, division) by name
    existing_es = (
        ExamSubject.objects.select_related("class_subject__subject")
        .filter(
            examination=examination,
            class_subject__division=division,
            class_subject__subject__name__iexact=clean_name,
        )
        .order_by("id")
        .first()
    )
    if existing_es is not None:
        if not existing_es.class_subject.is_active:
            existing_es.class_subject.is_active = True
            existing_es.class_subject.save(update_fields=["is_active", "updated_at"])
        if existing_es.max_marks != max_val:
            existing_es.max_marks = max_val
            existing_es.pass_marks = pass_marks
            existing_es.save(update_fields=["max_marks", "pass_marks", "updated_at"])
        return existing_es

    # 2. Next prefer a ClassSubject already assigned to this (academic_year, school_class, division) by name
    existing_cs = (
        ClassSubject.objects.select_related("subject")
        .filter(
            academic_year=examination.academic_year,
            school_class=school_class,
            division=division,
            subject__name__iexact=clean_name,
        )
        .order_by("id")
        .first()
    )
    if existing_cs is not None:
        subject = existing_cs.subject
    else:
        subject = Subject.objects.filter(name__iexact=clean_name).order_by("id").first()
        if subject is None:
            base_code = re.sub(r"[^A-Za-z0-9]+", "", clean_name.upper())[:20] or "SUBJ"
            code = base_code
            suffix = 1
            while Subject.objects.filter(code__iexact=code).exists():
                suffix_str = str(suffix)
                code = f"{base_code[: max(1, 20 - len(suffix_str))]}{suffix_str}"
                suffix += 1
            subject = Subject.objects.create(name=clean_name, code=code, is_active=True)
        elif not subject.is_active:
            subject.is_active = True
            subject.save(update_fields=["is_active", "updated_at"])

    cs, _ = ClassSubject.objects.get_or_create(
        academic_year=examination.academic_year,
        school_class=school_class,
        division=division,
        subject=subject,
        defaults={"is_active": True},
    )
    if not cs.is_active:
        cs.is_active = True
        cs.save(update_fields=["is_active", "updated_at"])

    es, created = ExamSubject.objects.get_or_create(
        examination=examination,
        class_subject=cs,
        defaults={"max_marks": max_val, "pass_marks": pass_marks},
    )
    if not created and es.max_marks != max_val:
        es.max_marks = max_val
        es.pass_marks = pass_marks
        es.save(update_fields=["max_marks", "pass_marks", "updated_at"])

    return es


@transaction.atomic
def permanently_delete_division_marks(
    *,
    school_class,
    division,
    examination=None,
    actor=None,
):
    """
    Permanently delete Mark records belonging ONLY to (school_class, division)
    (optionally scoped to a specific examination).
    Removes dependent Certificates and unpublishes affected ResultPublications
    so deleted marks cannot appear in student results, while preserving all
    Student, StudentProfile, User, Subject, Examination, Class, and Division records.
    """
    marks_qs = Mark.objects.filter(
        student__school_class=school_class,
        student__division=division,
    )
    if examination is not None:
        marks_qs = marks_qs.filter(exam_subject__examination=examination)

    deleted_count = marks_qs.count()
    if deleted_count > 0:
        marks_qs.delete()

    # Remove dependent certificates for this division (and exam if specified)
    certificates_deleted = 0
    try:
        Certificate = apps.get_model("certificates", "Certificate")
        cert_qs = Certificate.objects.filter(
            student__school_class=school_class,
            student__division=division,
        )
        if examination is not None:
            cert_qs = cert_qs.filter(examination=examination)
        certificates_deleted = cert_qs.count()
        if certificates_deleted > 0:
            cert_qs.delete()
    except LookupError:
        pass

    # Unpublish affected ResultPublications so deleted marks never appear in published results
    publications_unpublished = 0
    try:
        ResultPublication = apps.get_model("results", "ResultPublication")
        pub_qs = ResultPublication.objects.filter(
            division=division,
            examination__school_class=school_class,
            status="published",
        )
        if examination is not None:
            pub_qs = pub_qs.filter(examination=examination)
        publications_unpublished = pub_qs.update(
            status="unpublished",
            unpublished_at=timezone.now(),
            needs_republication=False,
        )
    except LookupError:
        pass

    scope = f"{school_class.name} - Division {division.name}"
    if examination is not None:
        scope = f"{scope} ({examination.name})"

    log_activity(
        actor=actor,
        action="marks_division_deleted",
        description=f"Permanently deleted {deleted_count} mark(s) for {scope}.",
        metadata={
            "school_class": school_class.name,
            "division": division.name,
            "examination": examination.name if examination else "All Examinations",
            "deleted_count": deleted_count,
            "certificates_deleted": certificates_deleted,
            "publications_unpublished": publications_unpublished,
        },
    )
    return {
        "deleted_count": deleted_count,
        "certificates_deleted": certificates_deleted,
        "publications_unpublished": publications_unpublished,
    }
