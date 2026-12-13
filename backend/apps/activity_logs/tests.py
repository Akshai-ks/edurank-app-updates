"""Tests for Teacher-only activity logs endpoint and 3-sheet dynamic Excel marks template."""

import openpyxl
from django.test import TestCase
from rest_framework.test import APIClient

from apps.academics.models import AcademicYear, Class, ClassSubject, Division, Subject
from apps.accounts.services import create_student_account, create_teacher_account
from apps.examinations.models import Examination, ExaminationType, ExamSubject
from apps.marks.excel_service import build_marks_template_workbook, validate_and_parse_marks_excel
from apps.students.services import create_student_record

from .services import log_activity


class ActivityLogAndExcelTemplateTests(TestCase):
    """Verify activity_logs RBAC and 3-sheet dynamic Excel marks workbook."""

    def setUp(self):
        self.client = APIClient()
        self.class_11 = Class.objects.get(name="Class 11")
        self.div_a = Division.objects.get(school_class=self.class_11, name="A")
        self.teacher_user, _ = create_teacher_account(
            username="teacher_logs",
            password="TeacherPass123!",
        )
        self.student_user, _, _ = create_student_account(
            register_number="99001",
            school_class=self.class_11,
            division=self.div_a,
        )

    def test_activity_logs_endpoint_enforces_teacher_only(self):
        log_activity(
            actor=self.teacher_user,
            action="test_action",
            description="Sample log entry",
        )
        self.assertEqual(self.client.get("/api/activity-logs/").status_code, 401)
        self.client.force_authenticate(user=self.student_user)
        self.assertEqual(self.client.get("/api/activity-logs/").status_code, 403)
        self.client.force_authenticate(user=self.teacher_user)
        res = self.client.get("/api/activity-logs/?limit=5")
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(res.data["data"]["count"], 1)

    def test_three_sheet_marks_template_and_subject_setup_validation(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        year = AcademicYear.objects.create(
            name="2026-2027", start_date="2026-06-01", end_date="2027-03-31", is_active=True
        )
        stu = create_student_record(
            full_name="Excel Test Student",
            register_number="99002",
            school_class=self.class_11,
            division=self.div_a,
            academic_year=year,
        )
        subj = Subject.objects.create(name="Physics", code="PHY99")
        cs = ClassSubject.objects.create(
            academic_year=year, school_class=self.class_11, division=self.div_a, subject=subj
        )
        etype = ExaminationType.objects.first()
        exam = Examination.objects.create(
            name="Unit Test 1",
            academic_year=year,
            school_class=self.class_11,
            exam_type=etype,
            start_date="2026-07-01",
            end_date="2026-07-05",
            created_by=self.teacher_user,
        )
        exam.divisions.add(self.div_a)
        ExamSubject.objects.create(examination=exam, class_subject=cs, max_marks=50, pass_marks=18)

        buf = build_marks_template_workbook(examination=exam, division=self.div_a)
        wb = openpyxl.load_workbook(buf)
        self.assertEqual(wb.sheetnames, ["Instructions", "Marks", "Subject Setup"])
        self.assertEqual(wb["Subject Setup"].cell(row=2, column=1).value, "Physics")
        self.assertEqual(wb["Subject Setup"].cell(row=2, column=3).value, 50)

        # Fill ABSENT for student and validate against Subject Setup
        ws_marks = wb["Marks"]
        ws_marks.cell(row=5, column=3, value="ABSENT")
        out_buf = SimpleUploadedFile("marks.xlsx", b"", content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        from io import BytesIO
        bio = BytesIO()
        wb.save(bio)
        bio.seek(0)
        out_buf = SimpleUploadedFile("marks.xlsx", bio.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        parsed = validate_and_parse_marks_excel(out_buf, examination=exam, division=self.div_a)
        self.assertEqual(parsed["valid_count"], 1)
        self.assertEqual(parsed["invalid_count"], 0)
        self.assertEqual(parsed["valid_entries"][0]["status"], "absent")
