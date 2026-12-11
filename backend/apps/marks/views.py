"""API views for manual mark entry, register listing, Excel template, and Excel import."""

from decimal import Decimal, InvalidOperation

from django.apps import apps as django_apps
from django.db import transaction
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from apps.academics.models import Class, ClassSubject, Division, Subject
from apps.academics.services import get_active_academic_year
from apps.accounts.permissions import IsTeacherUser
from apps.examinations.models import Examination, ExamSubject
from apps.results.models import ResultPublication
from apps.students.models import Student
from school_result_system.responses import api_error, api_success

from .excel_service import (
    build_marks_error_report_workbook,
    build_marks_template_workbook,
    validate_and_parse_marks_excel,
)
from .models import Mark
from .serializers import (
    BatchMarksSerializer,
    MarkSerializer,
    SingleMarkInputSerializer,
)
from .services import (
    parse_mark_input,
    permanently_delete_division_marks,
    resolve_division_exam_subjects,
    resolve_or_create_dynamic_exam_subject,
    save_marks_batch,
)


def _flag_republication_if_published(examination, division):
    from django.apps import apps as django_apps

    try:
        ResultPublication = django_apps.get_model("results", "ResultPublication")
        ResultPublication.objects.filter(
            examination=examination, division=division, status="published"
        ).update(needs_republication=True)
    except LookupError:
        pass


class MarkViewSet(viewsets.ModelViewSet):
    """Teacher-only marks management endpoints."""

    permission_classes = [IsTeacherUser]
    serializer_class = MarkSerializer
    pagination_class = None
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        qs = Mark.objects.select_related(
            "student",
            "exam_subject",
            "exam_subject__examination",
            "exam_subject__class_subject__subject",
            "exam_subject__class_subject__division",
        ).all()
        params = self.request.query_params
        if params.get("examination"):
            qs = qs.filter(exam_subject__examination_id=params["examination"])
        if params.get("division"):
            qs = qs.filter(exam_subject__class_subject__division_id=params["division"])
        if params.get("exam_subject"):
            qs = qs.filter(exam_subject_id=params["exam_subject"])
        if params.get("student"):
            qs = qs.filter(student_id=params["student"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        return qs

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        return api_success(data=self.get_serializer(qs, many=True).data)

    def retrieve(self, request, *args, **kwargs):
        return api_success(data=self.get_serializer(self.get_object()).data)

    def create(self, request, *args, **kwargs):
        """Support single mark entry or batch register save inside a transaction."""
        if "entries" in request.data:
            serializer = BatchMarksSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            exam_subject = serializer.validated_data["exam_subject"]
            saved = save_marks_batch(
                serializer.validated_data["parsed_entries"],
                actor=request.user,
                action="marks_manual_saved",
                description=f"Saved manual marks for {exam_subject.examination.name} - {exam_subject.class_subject.subject.name}",
            )
            warning = None
            if exam_subject.examination.publication_status == "published":
                warning = "Notice: This examination is already published. Review and republish results."
            return api_success(
                data=MarkSerializer(saved, many=True).data,
                message=f"Saved {len(saved)} mark entries.",
                meta={"warning": warning} if warning else None,
                status_code=status.HTTP_201_CREATED,
            )

        serializer = SingleMarkInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        saved = save_marks_batch(
            [
                {
                    "student": d["student"],
                    "exam_subject": d["exam_subject"],
                    "status": d["parsed_status"],
                    "marks_obtained": d["parsed_marks"],
                }
            ],
            actor=request.user,
            action="mark_saved",
            description=f"Saved mark for {d['student'].register_number}",
        )
        return api_success(
            data=MarkSerializer(saved[0]).data,
            message="Mark saved successfully.",
            status_code=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if "value" in request.data:
            status_val, marks_val, err = parse_mark_input(
                request.data.get("value"),
                instance.exam_subject.max_marks,
            )
            if err:
                return api_error(message=err, status_code=400, code="validation_error")
            with transaction.atomic():
                instance.status = status_val
                instance.marks_obtained = marks_val
                instance.entered_by = request.user
                instance.save(update_fields=["status", "marks_obtained", "entered_by", "updated_at"])
                _flag_republication_if_published(
                    instance.exam_subject.examination,
                    instance.exam_subject.class_subject.division,
                )
            return api_success(
                data=MarkSerializer(instance).data,
                message="Mark updated successfully.",
            )

        serializer = SingleMarkInputSerializer(
            data={
                "student": request.data.get("student", instance.student_id),
                "exam_subject": request.data.get("exam_subject", instance.exam_subject_id),
                "value": request.data.get("marks_obtained", ""),
            }
        )
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        with transaction.atomic():
            instance.status = d["parsed_status"]
            instance.marks_obtained = d["parsed_marks"]
            instance.entered_by = request.user
            instance.save(update_fields=["status", "marks_obtained", "entered_by", "updated_at"])
            _flag_republication_if_published(
                instance.exam_subject.examination,
                instance.exam_subject.class_subject.division,
            )
        return api_success(
            data=MarkSerializer(instance).data,
            message="Mark updated successfully.",
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        exam = instance.exam_subject.examination
        div = instance.exam_subject.class_subject.division
        with transaction.atomic():
            instance.delete()
            _flag_republication_if_published(exam, div)
        return api_success(data=None, message="Mark deleted successfully.")

    @action(detail=False, methods=["get"], url_path="register")
    def register(self, request):
        """Return all students in the ExamSubject's division with their current mark state."""
        es_id = request.query_params.get("exam_subject")
        if not es_id:
            return api_error(message="exam_subject query parameter is required.", status_code=400)

        exam_subject = (
            ExamSubject.objects.select_related(
                "examination",
                "examination__academic_year",
                "examination__school_class",
                "class_subject__division",
                "class_subject__subject",
            )
            .filter(pk=es_id)
            .first()
        )
        if not exam_subject:
            return api_error(message="Examination subject not found.", status_code=404)

        cs = exam_subject.class_subject
        students = list(
            Student.objects.filter(
                academic_year=exam_subject.examination.academic_year,
                school_class=cs.school_class,
                division=cs.division,
                is_active=True,
            ).order_by("register_number")
        )
        marks_by_student = {
            m.student_id: m
            for m in Mark.objects.filter(exam_subject=exam_subject, student__in=students)
        }

        rows = []
        for stu in students:
            m = marks_by_student.get(stu.id)
            rows.append(
                {
                    "student": stu.id,
                    "register_number": stu.register_number,
                    "student_name": stu.full_name,
                    "mark_id": m.id if m else None,
                    "status": m.status if m else "blank",
                    "marks_obtained": str(m.marks_obtained) if (m and m.marks_obtained is not None) else None,
                    "display_value": m.display_value if m else "",
                }
            )

        return api_success(
            data={
                "exam_subject": {
                    "id": exam_subject.id,
                    "examination": exam_subject.examination_id,
                    "examination_name": exam_subject.examination.name,
                    "publication_status": exam_subject.examination.publication_status,
                    "division_name": cs.division.name,
                    "subject_name": cs.subject.name,
                    "subject_code": cs.subject.code,
                    "max_marks": str(exam_subject.max_marks),
                    "pass_marks": str(exam_subject.pass_marks) if exam_subject.pass_marks is not None else None,
                },
                "rows": rows,
            }
        )

    def _resolve_exam_and_division(self, *, exam_id=None, class_id=None, div_id=None, actor=None):
        """
        Resolve (examination, division, exam_subjects) from either:
        - (examination, division), or
        - (school_class, division) without requiring the caller to select an examination.
        Returns (examination, division, exam_subjects, error_response).
        """
        if not div_id:
            return None, None, None, api_error(message="'division' parameter is required.", status_code=400)

        division = Division.objects.filter(pk=div_id).first()
        if not division:
            return None, None, None, api_error(message="Division not found.", status_code=404)

        examination = None
        school_class = None
        if exam_id:
            examination = Examination.objects.select_related("academic_year", "school_class").filter(pk=exam_id).first()
            if not examination:
                return None, None, None, api_error(message="Examination not found.", status_code=404)
            school_class = examination.school_class
        elif class_id:
            school_class = Class.objects.filter(pk=class_id).first()
            if not school_class:
                return None, None, None, api_error(message="Class not found.", status_code=404)
        else:
            return None, None, None, api_error(
                message="Provide 'school_class' and 'division' (or 'examination' and 'division').",
                status_code=400,
            )

        try:
            examination, exam_subjects = resolve_division_exam_subjects(
                school_class=school_class,
                division=division,
                examination=examination,
                actor=actor,
            )
        except ValueError as exc:
            return None, None, None, api_error(message=str(exc), status_code=400)

        return examination, division, exam_subjects, None

    @action(detail=False, methods=["get", "post"], url_path="class-register")
    def class_register(self, request):
        """
        GET: Return all students in the selected class & division with all configured subjects
             and their current marks (no examination selection required).
        POST: Save multi-subject marks for the selected class & division, with optional overwrite
              confirmation check.
        """
        source = request.query_params if request.method == "GET" else request.data
        exam_id = source.get("examination")
        class_id = source.get("school_class")
        div_id = source.get("division")

        examination, division, exam_subjects, err_resp = self._resolve_exam_and_division(
            exam_id=exam_id,
            class_id=class_id,
            div_id=div_id,
            actor=request.user,
        )
        if err_resp:
            return err_resp

        students = list(
            Student.objects.filter(
                academic_year=examination.academic_year,
                school_class=examination.school_class,
                division=division,
                is_active=True,
            ).order_by("register_number")
        )

        if request.method == "GET":
            marks_by_pair = {
                (m.student_id, m.exam_subject_id): m
                for m in Mark.objects.filter(exam_subject__in=exam_subjects, student__in=students)
            }
            subjects_data = [
                {
                    "exam_subject_id": es.id,
                    "subject_id": es.class_subject.subject_id,
                    "subject_name": es.class_subject.subject.name,
                    "subject_code": es.class_subject.subject.code,
                    "max_marks": str(es.max_marks),
                    "pass_marks": str(es.pass_marks) if es.pass_marks is not None else None,
                }
                for es in exam_subjects
            ]
            rows = []
            for stu in students:
                stu_marks = {}
                for es in exam_subjects:
                    m = marks_by_pair.get((stu.id, es.id))
                    stu_marks[str(es.id)] = {
                        "mark_id": m.id if m else None,
                        "status": m.status if m else "blank",
                        "marks_obtained": str(m.marks_obtained) if (m and m.marks_obtained is not None) else None,
                        "display_value": m.display_value if m else "",
                    }
                rows.append(
                    {
                        "student": stu.id,
                        "register_number": stu.register_number,
                        "student_name": stu.full_name,
                        "marks": stu_marks,
                    }
                )
            pub = ResultPublication.objects.filter(
                examination=examination, division=division
            ).first()
            return api_success(
                data={
                    "school_class": {
                        "id": examination.school_class_id,
                        "name": examination.school_class.name,
                    },
                    "division": {"id": division.id, "name": division.name},
                    "academic_year": examination.academic_year.name,
                    "examination": {
                        "id": examination.id,
                        "name": examination.name,
                        "publication_status": pub.status if pub else "draft",
                        "needs_republication": pub.needs_republication if pub else False,
                        "published_at": pub.published_at.isoformat() if (pub and pub.published_at) else None,
                    },
                    "subjects": subjects_data,
                    "rows": rows,
                }
            )

        # POST: validate & save multi-subject entries
        entries_raw = request.data.get("entries")
        if not isinstance(entries_raw, list) or not entries_raw:
            return api_error(message="No mark entries provided.", status_code=400)

        confirm_overwrite = bool(request.data.get("confirm_overwrite", False))
        students_map = {s.id: s for s in students}
        es_map = {es.id: es for es in exam_subjects}

        existing_marks = {
            (m.student_id, m.exam_subject_id): m
            for m in Mark.objects.filter(exam_subject__in=exam_subjects, student__in=students)
        }

        validated_entries = []
        row_errors = []
        overwrite_count = 0

        for idx, item in enumerate(entries_raw):
            stu_id = item.get("student")
            es_id = item.get("exam_subject")
            raw_value = item.get("raw_value", "")
            stu = students_map.get(stu_id)
            es = es_map.get(es_id)
            if not stu or not es:
                row_errors.append(f"Entry #{idx + 1}: Invalid student or subject for this class and division.")
                continue

            status_val, marks_val, err = parse_mark_input(raw_value, es.max_marks)
            if err:
                row_errors.append(
                    f"{stu.register_number} ({stu.full_name}) - {es.class_subject.subject.name}: {err}"
                )
                continue

            prev = existing_marks.get((stu.id, es.id))
            if prev and prev.status != "blank":
                prev_val = prev.display_value
                new_val = "AB" if status_val == "absent" else ("" if status_val == "blank" else str(marks_val))
                if str(prev_val) != str(new_val):
                    overwrite_count += 1

            validated_entries.append(
                {
                    "student": stu,
                    "exam_subject": es,
                    "status": status_val,
                    "marks_obtained": marks_val,
                }
            )

        if row_errors:
            return api_error(
                message=row_errors[0],
                errors={"details": row_errors},
                status_code=400,
                code="validation_error",
            )

        if overwrite_count > 0 and not confirm_overwrite:
            return api_error(
                message=(
                    f"{overwrite_count} existing mark entry(ies) will be overwritten. "
                    "Please confirm before saving."
                ),
                errors={"overwrite_count": overwrite_count},
                status_code=409,
                code="overwrite_confirmation_required",
            )

        saved = save_marks_batch(
            validated_entries,
            actor=request.user,
            action="marks_batch_saved",
            description=f"Saved marks for {examination.school_class.name} {division.name}",
        )
        return api_success(
            data={"saved_count": len(saved)},
            message=f"Saved {len(saved)} mark entries for {examination.school_class.name} {division.name}.",
        )

    @action(detail=False, methods=["post"], url_path="manual-entry")
    def manual_entry(self, request):
        """
        Save a single mark directly by specifying (school_class, division, student/register_number,
        subject_name, max_marks, raw_value) without requiring pre-configured subjects.
        """
        class_id = request.data.get("school_class")
        div_id = request.data.get("division")
        student_id = request.data.get("student")
        reg_no = str(request.data.get("register_number") or "").strip()
        subject_name = str(request.data.get("subject_name") or "").strip()
        raw_max = request.data.get("max_marks")
        raw_value = request.data.get("raw_value", "")
        confirm_overwrite = bool(request.data.get("confirm_overwrite", False))

        examination, division, _, err_resp = self._resolve_exam_and_division(
            class_id=class_id,
            div_id=div_id,
            actor=request.user,
        )
        if err_resp:
            return err_resp

        if not subject_name:
            return api_error(message="Subject name is required.", status_code=400)

        try:
            max_marks = Decimal(str(raw_max).strip())
            if not max_marks.is_finite() or max_marks <= 0:
                raise ValueError()
        except (InvalidOperation, ValueError, TypeError, AttributeError):
            return api_error(message="Maximum marks must be a positive number.", status_code=400)

        stu_qs = Student.objects.filter(
            academic_year=examination.academic_year,
            school_class=examination.school_class,
            division=division,
            is_active=True,
        )
        if student_id:
            student = stu_qs.filter(pk=student_id).first()
        elif reg_no:
            student = stu_qs.filter(register_number__iexact=reg_no).first()
        else:
            return api_error(message="Select a student or enter a register number.", status_code=400)

        if not student:
            return api_error(
                message=f"Student not found in {examination.school_class.name} Division {division.name}.",
                status_code=404,
            )

        status_val, marks_val, err = parse_mark_input(raw_value, max_marks)
        if err:
            return api_error(message=err, status_code=400, code="validation_error")

        with transaction.atomic():
            es = resolve_or_create_dynamic_exam_subject(
                school_class=examination.school_class,
                division=division,
                examination=examination,
                subject_name=subject_name,
                max_marks=max_marks,
            )
            existing = Mark.objects.filter(student=student, exam_subject=es).first()
            if existing and existing.status != "blank" and not confirm_overwrite:
                return api_error(
                    message=(
                        f"{student.full_name} already has '{existing.display_value}' in {es.class_subject.subject.name}. "
                        "Confirm to overwrite."
                    ),
                    status_code=status.HTTP_409_CONFLICT,
                    code="overwrite_confirmation_required",
                )

            saved = save_marks_batch(
                [
                    {
                        "student": student,
                        "exam_subject": es,
                        "status": status_val,
                        "marks_obtained": marks_val,
                    }
                ],
                actor=request.user,
                action="mark_manual_saved",
                description=f"Saved manual mark for {student.register_number} in {es.class_subject.subject.name}",
            )

        return api_success(
            data=MarkSerializer(saved[0]).data,
            message=f"Saved {es.class_subject.subject.name} mark for {student.full_name} ({student.register_number}).",
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["get", "post"], url_path="division-subjects")
    def division_subjects(self, request):
        """
        GET: List configured subjects (with max_marks and saved marks_count) for (school_class, division)
             plus all active Subjects in the database for selection.
        POST: Assign an existing Subject to (school_class, division) with max_marks.
        """
        source = request.query_params if request.method == "GET" else request.data
        class_id = source.get("school_class")
        div_id = source.get("division")

        examination, division, exam_subjects, err_resp = self._resolve_exam_and_division(
            class_id=class_id,
            div_id=div_id,
            actor=request.user,
        )
        if err_resp:
            return err_resp

        if request.method == "GET":
            configured = []
            for es in exam_subjects:
                marks_count = Mark.objects.filter(exam_subject=es).exclude(status="blank").count()
                configured.append(
                    {
                        "exam_subject_id": es.id,
                        "class_subject_id": es.class_subject_id,
                        "subject_id": es.class_subject.subject_id,
                        "subject_name": es.class_subject.subject.name,
                        "subject_code": es.class_subject.subject.code,
                        "max_marks": str(es.max_marks),
                        "pass_marks": str(es.pass_marks) if es.pass_marks is not None else None,
                        "marks_count": marks_count,
                    }
                )
            available = list(
                Subject.objects.filter(is_active=True)
                .order_by("name")
                .values("id", "name", "code")
            )
            return api_success(
                data={
                    "school_class": {"id": examination.school_class_id, "name": examination.school_class.name},
                    "division": {"id": division.id, "name": division.name},
                    "configured_subjects": configured,
                    "available_subjects": available,
                }
            )

        # POST: Add/assign subject with max_marks
        subject_id = request.data.get("subject")
        raw_max = request.data.get("max_marks")
        if not subject_id or raw_max is None or str(raw_max).strip() == "":
            return api_error(message="Both 'subject' and 'max_marks' are required.", status_code=400)

        subject = Subject.objects.filter(pk=subject_id, is_active=True).first()
        if not subject:
            return api_error(message="Selected subject not found.", status_code=404)

        try:
            max_marks = Decimal(str(raw_max).strip())
            if not max_marks.is_finite() or max_marks <= 0:
                raise ValueError()
        except (InvalidOperation, ValueError):
            return api_error(message="Maximum marks must be a positive number.", status_code=400)

        academic_year = examination.academic_year
        existing_cs = ClassSubject.objects.filter(
            academic_year=academic_year,
            school_class=examination.school_class,
            division=division,
            subject__name__iexact=subject.name,
        ).first()

        if existing_cs and existing_cs.is_active:
            return api_error(
                message=f"'{subject.name}' is already configured for {examination.school_class.name} Division {division.name}.",
                status_code=400,
                code="duplicate_subject",
            )

        pass_marks = (max_marks * Decimal("0.35")).quantize(Decimal("0.01"))
        with transaction.atomic():
            if existing_cs:
                existing_cs.is_active = True
                existing_cs.save(update_fields=["is_active", "updated_at"])
                cs = existing_cs
            else:
                cs = ClassSubject.objects.create(
                    academic_year=academic_year,
                    school_class=examination.school_class,
                    division=division,
                    subject=subject,
                    is_active=True,
                )
            es, _ = ExamSubject.objects.update_or_create(
                examination=examination,
                class_subject=cs,
                defaults={"max_marks": max_marks, "pass_marks": pass_marks},
            )

        return api_success(
            data={
                "exam_subject_id": es.id,
                "class_subject_id": cs.id,
                "subject_id": subject.id,
                "subject_name": subject.name,
                "subject_code": subject.code,
                "max_marks": str(es.max_marks),
                "marks_count": 0,
            },
            message=f"Added '{subject.name}' (Out of {max_marks}) to {examination.school_class.name} Division {division.name}.",
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["patch", "delete"], url_path=r"division-subjects/(?P<es_id>\d+)")
    def division_subject_detail(self, request, es_id=None):
        """
        PATCH: Update maximum marks for a configured subject in a class & division.
        DELETE: Remove a subject configuration from a class & division (warns if marks exist).
        """
        es = (
            ExamSubject.objects.select_related(
                "examination",
                "class_subject",
                "class_subject__school_class",
                "class_subject__division",
                "class_subject__subject",
            )
            .filter(pk=es_id)
            .first()
        )
        if not es:
            return api_error(message="Configured subject not found.", status_code=404)

        cs = es.class_subject
        subj_name = cs.subject.name

        if request.method == "PATCH":
            raw_max = request.data.get("max_marks")
            if raw_max is None or str(raw_max).strip() == "":
                return api_error(message="'max_marks' is required.", status_code=400)
            try:
                max_marks = Decimal(str(raw_max).strip())
                if not max_marks.is_finite() or max_marks <= 0:
                    raise ValueError()
            except (InvalidOperation, ValueError):
                return api_error(message="Maximum marks must be a positive number.", status_code=400)

            exceeding = Mark.objects.filter(
                exam_subject=es, status="entered", marks_obtained__gt=max_marks
            ).count()
            if exceeding > 0:
                return api_error(
                    message=f"Cannot set maximum marks to {max_marks}: {exceeding} saved mark(s) exceed {max_marks}.",
                    status_code=400,
                )

            with transaction.atomic():
                es.max_marks = max_marks
                es.pass_marks = (max_marks * Decimal("0.35")).quantize(Decimal("0.01"))
                es.save(update_fields=["max_marks", "pass_marks", "updated_at"])
                _flag_republication_if_published(es.examination, cs.division)

            return api_success(
                data={
                    "exam_subject_id": es.id,
                    "subject_name": subj_name,
                    "max_marks": str(es.max_marks),
                },
                message=f"Updated '{subj_name}' maximum marks to {es.max_marks}.",
            )

        # DELETE
        marks_count = Mark.objects.filter(exam_subject=es).exclude(status="blank").count()
        confirm = str(request.query_params.get("confirm", "false")).strip().lower() in ("true", "1", "yes")
        if marks_count > 0 and not confirm:
            return api_error(
                message=(
                    f"'{subj_name}' has {marks_count} saved mark record(s). "
                    "Deleting this subject will permanently remove those marks. Confirm to proceed."
                ),
                errors={"marks_count": marks_count},
                status_code=status.HTTP_409_CONFLICT,
                code="marks_exist_warning",
            )

        with transaction.atomic():
            exam = es.examination
            div = cs.division
            other_exams_exist = ExamSubject.objects.filter(class_subject=cs).exclude(pk=es.pk).exists()
            es.delete()
            if other_exams_exist:
                cs.is_active = False
                cs.save(update_fields=["is_active", "updated_at"])
            else:
                cs.delete()
            _flag_republication_if_published(exam, div)

        return api_success(
            data=None,
            message=f"Removed '{subj_name}' from {div.school_class.name} Division {div.name}.",
        )

    @action(detail=False, methods=["get"], url_path="template")
    def download_template(self, request):
        exam_id = request.query_params.get("examination")
        class_id = request.query_params.get("school_class")
        div_id = request.query_params.get("division")
        es_id = request.query_params.get("exam_subject")

        examination, division, _, err_resp = self._resolve_exam_and_division(
            exam_id=exam_id,
            class_id=class_id,
            div_id=div_id,
            actor=request.user,
        )
        if err_resp:
            return err_resp

        exam_subject = None
        if es_id:
            exam_subject = ExamSubject.objects.filter(
                pk=es_id, examination=examination, class_subject__division=division
            ).first()
            if not exam_subject:
                return api_error(message="Selected examination subject not found.", status_code=404)

        try:
            buffer = build_marks_template_workbook(
                examination=examination, division=division, exam_subject=exam_subject
            )
        except ValueError as exc:
            return api_error(message=str(exc), status_code=400)

        filename = f"marks_{examination.school_class.name}_{division.name}.xlsx".replace(" ", "_")
        response = HttpResponse(
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    @action(detail=False, methods=["post"], url_path="import")
    def import_excel(self, request):
        uploaded_file = request.FILES.get("file")
        exam_id = request.data.get("examination")
        class_id = request.data.get("school_class")
        div_id = request.data.get("division")
        mode = str(request.data.get("mode", "preview")).strip().lower()
        allow_update = str(request.data.get("allow_update", "true")).strip().lower() in ("true", "1", "yes")

        if not uploaded_file:
            return api_error(message="Please upload an Excel (.xlsx) file.", status_code=400)
        if mode not in ("preview", "confirm"):
            return api_error(message="Invalid mode. Use 'preview' or 'confirm'.", status_code=400)

        examination, division, _, err_resp = self._resolve_exam_and_division(
            exam_id=exam_id,
            class_id=class_id,
            div_id=div_id,
            actor=request.user,
        )
        if err_resp:
            return err_resp

        try:
            parsed = validate_and_parse_marks_excel(
                uploaded_file,
                examination=examination,
                division=division,
                allow_update=allow_update,
                materialize_subjects=(mode == "confirm"),
            )
        except ValueError as exc:
            return api_error(message=str(exc), status_code=400, code="invalid_excel")

        if mode == "preview":
            return api_success(
                data={
                    "mode": "preview",
                    "total_rows": parsed["total_rows"],
                    "valid_count": parsed["valid_count"],
                    "invalid_count": parsed["invalid_count"],
                    "overwrite_count": parsed.get("overwrite_count", 0),
                    "detected_subjects": parsed.get("detected_subjects", []),
                    "preview_rows": parsed["preview_rows"],
                    "invalid_rows": parsed["invalid_rows"],
                },
                message="Marks Excel validated. Review the preview before confirming.",
            )

        if parsed["invalid_count"] > 0:
            return api_error(
                message=f"Import aborted: {parsed['invalid_count']} invalid row(s) found.",
                errors={
                    "invalid_count": parsed["invalid_count"],
                    "invalid_rows": parsed["invalid_rows"],
                },
                status_code=400,
                code="import_validation_failed",
            )

        if not parsed["valid_entries"]:
            return api_error(message="No mark rows found in the uploaded file.", status_code=400)

        saved = save_marks_batch(
            parsed["valid_entries"],
            actor=request.user,
            action="marks_excel_imported",
            description=f"Imported Excel marks for {examination.name} (Div {division.name})",
        )
        return api_success(
            data={"mode": "confirm", "saved_count": len(saved)},
            message=f"Successfully saved {len(saved)} mark entries from Excel.",
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="import-errors")
    def download_error_report(self, request):
        invalid_rows = request.data.get("invalid_rows")
        if not isinstance(invalid_rows, list) or not invalid_rows:
            return api_error(message="No invalid rows provided.", status_code=400)

        buffer = build_marks_error_report_workbook(invalid_rows)
        response = HttpResponse(
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="marks_import_errors.xlsx"'
        return response

    @action(detail=False, methods=["get"], url_path="division-delete-impact")
    def division_delete_impact(self, request):
        """Return counts of marks, certificates, and published results affected in the selected class & division."""
        class_id = request.query_params.get("school_class")
        div_id = request.query_params.get("division")
        exam_id = request.query_params.get("examination")
        if not class_id or not div_id:
            return api_error(message="school_class and division are required.", status_code=400)

        school_class = Class.objects.filter(pk=class_id).first()
        division = Division.objects.filter(pk=div_id).first()
        if not school_class or not division or division.school_class_id != school_class.id:
            return api_error(message="Invalid class or division.", status_code=400)

        examination = None
        if exam_id:
            examination = Examination.objects.filter(pk=exam_id, school_class=school_class).first()
            if not examination:
                return api_error(message="Selected examination not found for this class.", status_code=404)

        marks_qs = Mark.objects.filter(student__school_class=school_class, student__division=division)
        if examination is not None:
            marks_qs = marks_qs.filter(exam_subject__examination=examination)

        Certificate = django_apps.get_model("certificates", "Certificate")
        cert_qs = Certificate.objects.filter(student__school_class=school_class, student__division=division)
        if examination is not None:
            cert_qs = cert_qs.filter(examination=examination)

        pub_qs = ResultPublication.objects.filter(
            division=division, examination__school_class=school_class, status="published"
        )
        if examination is not None:
            pub_qs = pub_qs.filter(examination=examination)

        return api_success(
            data={
                "school_class_name": school_class.name,
                "division_name": division.name,
                "examination_name": examination.name if examination else "All Examinations",
                "marks_count": marks_qs.count(),
                "certificates_count": cert_qs.count(),
                "publications_count": pub_qs.count(),
            }
        )

    @action(detail=False, methods=["post"], url_path="division-delete")
    def division_delete(self, request):
        """Permanently delete all marks for the selected class and division (preserving student accounts)."""
        class_id = request.data.get("school_class")
        div_id = request.data.get("division")
        exam_id = request.data.get("examination")
        if not class_id or not div_id:
            return api_error(message="school_class and division are required.", status_code=400)

        school_class = Class.objects.filter(pk=class_id).first()
        division = Division.objects.filter(pk=div_id).first()
        if not school_class or not division or division.school_class_id != school_class.id:
            return api_error(message="Invalid class or division.", status_code=400)

        examination = None
        if exam_id:
            examination = Examination.objects.filter(pk=exam_id, school_class=school_class).first()
            if not examination:
                return api_error(message="Selected examination not found for this class.", status_code=404)

        result = permanently_delete_division_marks(
            school_class=school_class,
            division=division,
            examination=examination,
            actor=request.user,
        )
        return api_success(
            data=result,
            message=(
                f"Permanently deleted {result['deleted_count']} mark(s) from "
                f"{school_class.name} Division {division.name}. Student accounts were preserved."
            ),
        )
