"""Reusable result calculation and grading service for Teacher, Student, Report, and Certificate modules."""

from decimal import Decimal, ROUND_HALF_UP

from django.apps import apps
from django.db import transaction
from django.utils import timezone

from apps.activity_logs.services import log_activity
from apps.examinations.models import ExamSubject, GradingScale
from apps.marks.models import Mark
from apps.students.models import Student, StudentEnrollment

from .models import ResultPublication, ResultRuleConfig

TWO_PLACES = Decimal("0.01")


def _q(val):
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def get_default_result_rule_config():
    """Return the default ResultRuleConfig or an unsaved default instance."""
    cfg = ResultRuleConfig.objects.filter(is_default=True).first()
    if cfg is not None:
        return cfg
    return ResultRuleConfig(
        name="Default Rules",
        is_default=True,
        include_absent_in_max_marks=True,
        absent_fails_subject=True,
        allow_publish_with_incomplete=False,
    )


def resolve_grade(percentage, grading_scale=None):
    """Resolve percentage (0-100) to (grade_name, description) from database GradeRules."""
    scale = grading_scale or GradingScale.objects.filter(is_default=True, is_active=True).first()
    if scale is None:
        return "N/A", ""

    pct = _q(Decimal(percentage))
    rule = (
        scale.rules.filter(min_percentage__lte=pct, max_percentage__gte=pct)
        .order_by("-min_percentage")
        .first()
    )
    if rule is None:
        return "N/A", ""
    return rule.grade_name, rule.description


def calculate_student_exam_result(
    student,
    examination,
    *,
    rule_config=None,
    exam_subjects=None,
    marks_map=None,
):
    """
    Calculate subject-wise and overall result for one student in an examination.
    Uses actual configured maximum marks and configurable grading/absence rules.
    """
    cfg = rule_config or get_default_result_rule_config()

    if exam_subjects is None:
        exam_subjects = list(
            ExamSubject.objects.select_related("class_subject__subject")
            .filter(examination=examination, class_subject__division=student.division)
            .order_by("class_subject__subject__name")
        )

    if marks_map is None:
        marks_map = {
            m.exam_subject_id: m
            for m in Mark.objects.filter(student=student, exam_subject__in=exam_subjects)
        }

    subject_results = []
    total_obtained = Decimal("0.00")
    total_max_marks = Decimal("0.00")
    missing_compulsory = []
    any_compulsory_failed = False

    for es in exam_subjects:
        subj = es.class_subject.subject
        mark = marks_map.get(es.id)
        status_val = mark.status if mark else "blank"
        max_marks = Decimal(es.max_marks)
        pass_marks = Decimal(es.pass_marks) if es.pass_marks is not None else None

        if status_val == "blank":
            if es.is_compulsory:
                missing_compulsory.append(subj.name)
            subject_results.append(
                {
                    "exam_subject_id": es.id,
                    "subject_id": subj.id,
                    "subject_name": subj.name,
                    "subject_code": subj.code,
                    "status": "blank",
                    "display_marks": "Not Entered",
                    "marks_obtained": None,
                    "max_marks": float(max_marks),
                    "pass_marks": float(pass_marks) if pass_marks is not None else None,
                    "percentage": None,
                    "is_compulsory": es.is_compulsory,
                    "passed": None,
                }
            )
            continue

        if status_val == "absent":
            absent_fails = es.result_rules.get("absent_counts_as_fail", cfg.absent_fails_subject)
            subj_passed = not absent_fails
            if es.is_compulsory and not subj_passed:
                any_compulsory_failed = True
            if cfg.include_absent_in_max_marks:
                total_max_marks += max_marks

            subject_results.append(
                {
                    "exam_subject_id": es.id,
                    "subject_id": subj.id,
                    "subject_name": subj.name,
                    "subject_code": subj.code,
                    "status": "absent",
                    "display_marks": "Absent",
                    "marks_obtained": None,
                    "max_marks": float(max_marks),
                    "pass_marks": float(pass_marks) if pass_marks is not None else None,
                    "percentage": 0.0 if cfg.include_absent_in_max_marks else None,
                    "is_compulsory": es.is_compulsory,
                    "passed": subj_passed,
                }
            )
            continue

        # status == "entered" (includes 0 as valid numeric mark)
        obtained = Decimal(mark.marks_obtained)
        total_obtained += obtained
        total_max_marks += max_marks
        subj_pct = _q((obtained / max_marks) * Decimal("100")) if max_marks > 0 else Decimal("0.00")
        subj_passed = True if pass_marks is None else (obtained >= pass_marks)
        if es.is_compulsory and not subj_passed:
            any_compulsory_failed = True

        subject_results.append(
            {
                "exam_subject_id": es.id,
                "subject_id": subj.id,
                "subject_name": subj.name,
                "subject_code": subj.code,
                "status": "entered",
                "display_marks": mark.display_value,
                "marks_obtained": float(obtained),
                "max_marks": float(max_marks),
                "pass_marks": float(pass_marks) if pass_marks is not None else None,
                "percentage": float(subj_pct),
                "is_compulsory": es.is_compulsory,
                "passed": subj_passed,
            }
        )

    is_complete = len(missing_compulsory) == 0
    if total_max_marks > 0:
        overall_percentage = _q((total_obtained / total_max_marks) * Decimal("100"))
    else:
        overall_percentage = Decimal("0.00")

    grade_name, grade_desc = resolve_grade(overall_percentage, examination.grading_scale)

    if not is_complete and not cfg.allow_publish_with_incomplete:
        result_status = "Incomplete"
    elif any_compulsory_failed:
        result_status = "Fail"
    elif not exam_subjects:
        result_status = "Incomplete"
    else:
        result_status = "Pass"

    return {
        "student_id": student.id,
        "register_number": student.register_number,
        "student_name": student.full_name,
        "subjects": subject_results,
        "total_marks_obtained": float(_q(total_obtained)),
        "total_max_marks": float(_q(total_max_marks)),
        "percentage": float(overall_percentage),
        "grade": grade_name,
        "grade_description": grade_desc,
        "result_status": result_status,
        "is_complete": is_complete,
        "missing_compulsory_subjects": missing_compulsory,
    }


def calculate_division_results(examination, division, *, rule_config=None):
    """Calculate results for all active students in a division and summarize readiness."""
    cfg = rule_config or get_default_result_rule_config()
    exam_subjects = list(
        ExamSubject.objects.select_related("class_subject__subject")
        .filter(examination=examination, class_subject__division=division)
        .order_by("class_subject__subject__name")
    )
    students = list(
        Student.objects.filter(
            academic_year=examination.academic_year,
            school_class=examination.school_class,
            division=division,
            is_active=True,
        ).order_by("register_number")
    )

    all_marks = Mark.objects.filter(student__in=students, exam_subject__in=exam_subjects)
    marks_by_student = {}
    for m in all_marks:
        marks_by_student.setdefault(m.student_id, {})[m.exam_subject_id] = m

    results = []
    incomplete_count = 0
    for stu in students:
        res = calculate_student_exam_result(
            stu,
            examination,
            rule_config=cfg,
            exam_subjects=exam_subjects,
            marks_map=marks_by_student.get(stu.id, {}),
        )
        if not res["is_complete"]:
            incomplete_count += 1
        results.append(res)

    pub = ResultPublication.objects.filter(examination=examination, division=division).first()
    is_ready = bool(
        exam_subjects
        and students
        and (incomplete_count == 0 or cfg.allow_publish_with_incomplete)
    )

    return {
        "examination": {
            "id": examination.id,
            "name": examination.name,
            "academic_year_name": examination.academic_year.name,
            "school_class_name": examination.school_class.name,
            "division_name": division.name,
            "publication_status": pub.status if pub else examination.publication_status,
            "needs_republication": pub.needs_republication if pub else False,
            "published_at": pub.published_at.isoformat() if (pub and pub.published_at) else None,
        },
        "readiness": {
            "total_students": len(students),
            "configured_subjects": len(exam_subjects),
            "complete_count": len(students) - incomplete_count,
            "incomplete_count": incomplete_count,
            "is_ready_for_publication": is_ready,
            "allow_publish_with_incomplete": cfg.allow_publish_with_incomplete,
        },
        "results": results,
    }


def _sync_examination_publication_status(examination):
    """Keep Examination.publication_status aligned with its division ResultPublications."""
    pubs = list(ResultPublication.objects.filter(examination=examination))
    if any(p.status == "published" for p in pubs):
        examination.publication_status = "published"
    elif pubs and all(p.status == "unpublished" for p in pubs):
        examination.publication_status = "unpublished"
    else:
        examination.publication_status = "draft"
    examination.save(update_fields=["publication_status", "updated_at"])


@transaction.atomic
def publish_division_results(examination, division, *, actor):
    """Validate completeness and publish results for a division."""
    division_data = calculate_division_results(examination, division)
    readiness = division_data["readiness"]

    if readiness["configured_subjects"] == 0:
        raise ValueError("Cannot publish: no examination subjects are configured for this division.")
    if readiness["total_students"] == 0:
        raise ValueError("Cannot publish: no active students found in this division.")
    if not readiness["is_ready_for_publication"]:
        raise ValueError(
            f"Cannot publish: {readiness['incomplete_count']} student(s) have missing compulsory marks."
        )

    existing = ResultPublication.objects.filter(examination=examination, division=division).first()
    is_republish = existing is not None and (
        existing.published_at is not None or existing.status == "unpublished"
    )

    pub, _ = ResultPublication.objects.update_or_create(
        examination=examination,
        division=division,
        defaults={
            "status": "published",
            "published_by": actor,
            "published_at": timezone.now(),
            "needs_republication": False,
        },
    )
    _sync_examination_publication_status(examination)

    # Automatically provision Certificate records for all active students in this division
    try:
        from apps.certificates.models import Certificate

        div_students = Student.objects.filter(
            academic_year=examination.academic_year,
            school_class=examination.school_class,
            division=division,
            is_active=True,
        )
        for stu in div_students:
            Certificate.objects.get_or_create(
                student=stu,
                examination=examination,
                defaults={
                    "division": division,
                    "certificate_number": f"CERT-{examination.id}-{stu.id}",
                    "issued_by": actor if getattr(actor, "is_authenticated", False) else None,
                },
            )
    except Exception:
        pass

    action = "results_republished" if is_republish else "results_published"
    log_activity(
        actor=actor,
        action=action,
        description=(
            f"{'Republished' if is_republish else 'Published'} results for "
            f"{examination.name} ({examination.school_class.name} {division.name})."
        ),
        metadata={"examination_id": examination.id, "division_id": division.id},
    )

    # Automatic notification on result publication / republication
    try:
        from apps.notifications.services import create_notification_for_audience

        notif_type = "result_republished" if is_republish else "result_published"
        notif_title = (
            f"Results Republished: {examination.name}"
            if is_republish
            else f"Results Published: {examination.name}"
        )
        notif_msg = (
            f"Your results for {examination.name} ({examination.school_class.name} - {division.name}) "
            f"have been {'updated and republished' if is_republish else 'published'}."
        )
        create_notification_for_audience(
            title=notif_title,
            message=notif_msg,
            target_type="division",
            target_division=division,
            notification_type=notif_type,
            created_by=actor,
        )
    except Exception:
        pass

    return pub, is_republish


def auto_publish_division_results(examination, division, *, actor=None):
    """
    Automatically calculate and publish results for (examination, division) after
    valid mark submission, while respecting Principal 'unpublished' state and
    completeness rules.
    """
    existing = ResultPublication.objects.filter(examination=examination, division=division).first()
    if existing is not None and existing.status == "unpublished":
        return {"published": False, "reason": "Results are currently unpublished by Principal."}

    try:
        publish_division_results(examination, division, actor=actor)
        return {"published": True, "reason": None}
    except ValueError as exc:
        return {"published": False, "reason": str(exc)}


@transaction.atomic
def unpublish_division_results(examination, division, *, actor):
    """Unpublish results for a division so teachers can make corrections."""
    pub, _ = ResultPublication.objects.update_or_create(
        examination=examination,
        division=division,
        defaults={
            "status": "unpublished",
            "unpublished_at": timezone.now(),
        },
    )
    _sync_examination_publication_status(examination)

    # Automatically provision Certificate records for all active students in this division
    try:
        from apps.certificates.models import Certificate

        div_students = Student.objects.filter(
            academic_year=examination.academic_year,
            school_class=examination.school_class,
            division=division,
            is_active=True,
        )
        for stu in div_students:
            Certificate.objects.get_or_create(
                student=stu,
                examination=examination,
                defaults={
                    "division": division,
                    "certificate_number": f"CERT-{examination.id}-{stu.id}",
                    "issued_by": actor if getattr(actor, "is_authenticated", False) else None,
                },
            )
    except Exception:
        pass
    log_activity(
        actor=actor,
        action="results_unpublished",
        description=f"Unpublished results for {examination.name} ({examination.school_class.name} {division.name}).",
        metadata={"examination_id": examination.id, "division_id": division.id},
    )
    return pub


def get_student_published_results(student, *, examination_id=None):
    """
    Return ONLY published examination results belonging to the authenticated student.
    Preserves access across all enrolled academic years and divisions.
    """
    enrollments = list(
        StudentEnrollment.objects.select_related("academic_year", "school_class", "division")
        .filter(student=student)
    )
    if not enrollments:
        enrollments_pairs = [(student.academic_year_id, student.school_class_id, student.division_id)]
    else:
        enrollments_pairs = [
            (e.academic_year_id, e.school_class_id, e.division_id) for e in enrollments
        ]

    pubs = ResultPublication.objects.select_related(
        "examination",
        "examination__academic_year",
        "examination__school_class",
        "examination__exam_type",
        "examination__grading_scale",
        "division",
    ).filter(status="published")

    if examination_id is not None:
        pubs = pubs.filter(examination_id=examination_id)

    matched_pubs = [
        p
        for p in pubs.order_by("-examination__start_date", "-published_at")
        if (p.examination.academic_year_id, p.examination.school_class_id, p.division_id)
        in enrollments_pairs
    ]

    results = []
    for pub in matched_pubs:
        exam = pub.examination
        # Use student's division at that enrollment
        original_div = student.division
        student.division = pub.division
        try:
            calc = calculate_student_exam_result(student, exam)
        finally:
            student.division = original_div

        results.append(
            {
                "examination_id": exam.id,
                "examination_name": exam.name,
                "exam_type": exam.exam_type.name,
                "academic_year": exam.academic_year.name,
                "school_class": exam.school_class.name,
                "division": pub.division.name,
                "start_date": exam.start_date.isoformat(),
                "end_date": exam.end_date.isoformat(),
                "published_at": pub.published_at.isoformat() if pub.published_at else None,
                **calc,
            }
        )
    return results


def get_student_dashboard_data(student):
    """Build Student Portal dashboard payload from real published results and notifications."""
    published_results = get_student_published_results(student)
    latest = published_results[0] if published_results else None

    recent_notifications = []
    try:
        NotificationRecipient = apps.get_model("notifications", "NotificationRecipient")
        recs = (
            NotificationRecipient.objects.select_related("notification")
            .filter(student=student)
            .order_by("-notification__created_at")[:5]
        )
        for rec in recs:
            n = rec.notification
            recent_notifications.append(
                {
                    "id": n.id,
                    "title": n.title,
                    "message": n.message,
                    "is_read": rec.is_read,
                    "created_at": n.created_at.isoformat(),
                }
            )
    except LookupError:
        pass

    return {
        "student": {
            "id": student.id,
            "full_name": student.full_name,
            "register_number": student.register_number,
            "school_class": student.school_class.name,
            "division": student.division.name,
            "academic_year": student.academic_year.name,
            "photo_url": student.photo.url if student.photo else None,
        },
        "latest_published_result": latest,
        "available_examinations": [
            {
                "examination_id": r["examination_id"],
                "examination_name": r["examination_name"],
                "academic_year": r["academic_year"],
                "percentage": r["percentage"],
                "grade": r["grade"],
                "result_status": r["result_status"],
            }
            for r in published_results
        ],
        "recent_notifications": recent_notifications,
    }


def _constructive_feedback(student_pct, avg_pct, highest_pct):
    if student_pct is None:
        return "Marks are not available for this subject."
    if highest_pct is not None and student_pct >= highest_pct - Decimal("5.00"):
        return "You are close to the division's highest mark."
    if avg_pct is not None and student_pct > avg_pct:
        return "You scored above the class average."
    if avg_pct is not None and student_pct == avg_pct:
        return "You scored right at the class average."
    return "Keep practising this subject."


def get_student_performance_data(student, *, examination_id=None):
    """
    Return aggregate-only performance comparisons for the authenticated student.
    NEVER exposes other students' names, register numbers, or individual marks.
    """
    published_results = get_student_published_results(student)
    if not published_results:
        return {
            "selected_examination": None,
            "available_examinations": [],
            "subject_comparisons": [],
            "personal_progress": [],
        }

    selected = published_results[0]
    if examination_id is not None:
        matched = next((r for r in published_results if r["examination_id"] == examination_id), None)
        if matched is None:
            return None
        selected = matched

    # Batch-fetch entered marks for all ExamSubjects in this examination (eliminates N+1 queries)
    es_ids = [subj["exam_subject_id"] for subj in selected["subjects"]]
    marks_by_es = {}
    for es_id, val in Mark.objects.filter(
        exam_subject_id__in=es_ids,
        status="entered",
        marks_obtained__isnull=False,
    ).values_list("exam_subject_id", "marks_obtained"):
        marks_by_es.setdefault(es_id, []).append(val)

    # Compute division-level aggregate percentages per ExamSubject
    subject_comparisons = []
    for subj in selected["subjects"]:
        es_id = subj["exam_subject_id"]
        max_marks = Decimal(str(subj["max_marks"]))

        entered_marks = marks_by_es.get(es_id, [])
        if entered_marks and max_marks > 0:
            pcts = [((Decimal(m) / max_marks) * Decimal("100")) for m in entered_marks]
            avg_pct = _q(sum(pcts) / Decimal(len(pcts)))
            highest_pct = _q(max(pcts))
        else:
            avg_pct = None
            highest_pct = None

        stu_pct = Decimal(str(subj["percentage"])) if subj["percentage"] is not None else None
        subject_comparisons.append(
            {
                "subject_name": subj["subject_name"],
                "subject_code": subj["subject_code"],
                "max_marks": subj["max_marks"],
                "your_marks_percentage": float(stu_pct) if stu_pct is not None else None,
                "class_average_percentage": float(avg_pct) if avg_pct is not None else None,
                "division_highest_percentage": float(highest_pct) if highest_pct is not None else None,
                "feedback": _constructive_feedback(stu_pct, avg_pct, highest_pct),
            }
        )

    # Personal progress chronologically across published examinations
    personal_progress = [
        {
            "examination_id": r["examination_id"],
            "examination_name": r["examination_name"],
            "academic_year": r["academic_year"],
            "percentage": r["percentage"],
            "grade": r["grade"],
        }
        for r in reversed(published_results)
    ]

    return {
        "selected_examination": {
            "examination_id": selected["examination_id"],
            "examination_name": selected["examination_name"],
            "academic_year": selected["academic_year"],
            "percentage": selected["percentage"],
            "grade": selected["grade"],
        },
        "available_examinations": [
            {
                "examination_id": r["examination_id"],
                "examination_name": r["examination_name"],
                "academic_year": r["academic_year"],
            }
            for r in published_results
        ],
        "subject_comparisons": subject_comparisons,
        "personal_progress": personal_progress,
    }
