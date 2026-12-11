"""Tests for Module 07: Examination Management, Flexible Max Marks, and Grading Rules."""

from django.test import TestCase
from rest_framework.test import APIClient

from apps.academics.models import AcademicYear, Class, ClassSubject, Division, Subject
from apps.accounts.services import create_student_account, create_teacher_account

from .models import Examination, ExaminationType, ExamSubject, GradingScale


class ExaminationManagementTests(TestCase):
    """Verify examination creation, ClassSubject selection, flexible marks, and grading rules."""

    def setUp(self):
        self.client = APIClient()
        self.year = AcademicYear.objects.create(
            name="2025-2026",
            start_date="2025-06-01",
            end_date="2026-03-31",
            is_active=True,
        )
        self.class_11 = Class.objects.get(name="Class 11")
        self.class_12 = Class.objects.get(name="Class 12")
        self.div_a = Division.objects.get(school_class=self.class_11, name="A")
        self.div_b = Division.objects.get(school_class=self.class_11, name="B")
        self.div_12a = Division.objects.get(school_class=self.class_12, name="A")

        self.eng = Subject.objects.create(name="English", code="ENG")
        self.cs = Subject.objects.create(name="Computer Science Internal", code="CSI")
        self.math = Subject.objects.create(name="Mathematics Unit Test", code="MUT")

        self.cs_11a_eng = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.eng
        )
        self.cs_11a_cs = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.cs
        )
        self.cs_11b_math = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_b, subject=self.math
        )

        self.teacher_user, _ = create_teacher_account(
            username="exam_teacher",
            password="TeacherPass123!",
        )
        self.client.force_authenticate(user=self.teacher_user)

    def test_seeded_exam_types_and_default_grading_scale(self):
        self.assertGreaterEqual(ExaminationType.objects.count(), 6)
        self.assertTrue(GradingScale.objects.filter(is_default=True).exists())

    def test_examination_creation_validation_and_duplicate_prevention(self):
        exam_type = ExaminationType.objects.get(code="FIRST_TERM")

        # Invalid dates rejected
        bad_dates = self.client.post(
            "/api/examinations/",
            {
                "name": "First Terminal 2025",
                "academic_year": self.year.id,
                "school_class": self.class_11.id,
                "divisions": [self.div_a.id],
                "exam_type": exam_type.id,
                "start_date": "2025-10-10",
                "end_date": "2025-10-05",
            },
            format="json",
        )
        self.assertEqual(bad_dates.status_code, 400)

        # Division from another class rejected
        bad_div = self.client.post(
            "/api/examinations/",
            {
                "name": "First Terminal 2025",
                "academic_year": self.year.id,
                "school_class": self.class_11.id,
                "divisions": [self.div_12a.id],
                "exam_type": exam_type.id,
                "start_date": "2025-10-01",
                "end_date": "2025-10-10",
            },
            format="json",
        )
        self.assertEqual(bad_div.status_code, 400)

        # Valid creation
        ok = self.client.post(
            "/api/examinations/",
            {
                "name": "First Terminal 2025",
                "academic_year": self.year.id,
                "school_class": self.class_11.id,
                "divisions": [self.div_a.id],
                "exam_type": exam_type.id,
                "start_date": "2025-10-01",
                "end_date": "2025-10-10",
            },
            format="json",
        )
        self.assertEqual(ok.status_code, 201)

        # Duplicate examination rejected
        dup = self.client.post(
            "/api/examinations/",
            {
                "name": "first terminal 2025",
                "academic_year": self.year.id,
                "school_class": self.class_11.id,
                "divisions": [self.div_a.id],
                "exam_type": exam_type.id,
                "start_date": "2025-10-01",
                "end_date": "2025-10-10",
            },
            format="json",
        )
        self.assertEqual(dup.status_code, 400)

    def test_flexible_max_marks_and_class_subject_selection(self):
        exam_type = ExaminationType.objects.get(code="INTERNAL")
        exam = Examination.objects.create(
            name="Internal Assessment 1",
            academic_year=self.year,
            school_class=self.class_11,
            exam_type=exam_type,
            start_date="2025-08-01",
            end_date="2025-08-05",
        )
        exam.divisions.add(self.div_a)

        # Available subjects returns only Class 11 A assignments (not Class 11 B)
        avail = self.client.get(f"/api/examinations/{exam.id}/available-subjects/")
        self.assertEqual(avail.status_code, 200)
        avail_ids = {item["id"] for item in avail.data["data"]}
        self.assertEqual(avail_ids, {self.cs_11a_eng.id, self.cs_11a_cs.id})

        # Max marks <= 0 rejected
        zero_max = self.client.post(
            "/api/exam-subjects/",
            {"examination": exam.id, "class_subject": self.cs_11a_eng.id, "max_marks": 0},
            format="json",
        )
        self.assertEqual(zero_max.status_code, 400)

        # Pass marks > max marks rejected
        bad_pass = self.client.post(
            "/api/exam-subjects/",
            {"examination": exam.id, "class_subject": self.cs_11a_cs.id, "max_marks": 20, "pass_marks": 25},
            format="json",
        )
        self.assertEqual(bad_pass.status_code, 400)

        # Division B subject not in exam rejected
        wrong_div = self.client.post(
            "/api/exam-subjects/",
            {"examination": exam.id, "class_subject": self.cs_11b_math.id, "max_marks": 25},
            format="json",
        )
        self.assertEqual(wrong_div.status_code, 400)

        # Valid flexible max marks (100 and 20)
        r1 = self.client.post(
            "/api/exam-subjects/",
            {"examination": exam.id, "class_subject": self.cs_11a_eng.id, "max_marks": 100, "pass_marks": 35},
            format="json",
        )
        r2 = self.client.post(
            "/api/exam-subjects/",
            {"examination": exam.id, "class_subject": self.cs_11a_cs.id, "max_marks": 20, "pass_marks": 8},
            format="json",
        )
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(ExamSubject.objects.filter(examination=exam).count(), 2)

    def test_grading_scale_and_overlap_validation(self):
        scale_res = self.client.post(
            "/api/grading-scales/",
            {"name": "Custom Scale", "is_default": False},
            format="json",
        )
        self.assertEqual(scale_res.status_code, 201)
        scale_id = scale_res.data["data"]["id"]

        ok_rule = self.client.post(
            "/api/grade-rules/",
            {"grading_scale": scale_id, "grade_name": "A", "min_percentage": 80, "max_percentage": 100},
            format="json",
        )
        self.assertEqual(ok_rule.status_code, 201)

        # Overlapping percentage range rejected
        overlap = self.client.post(
            "/api/grade-rules/",
            {"grading_scale": scale_id, "grade_name": "B", "min_percentage": 70, "max_percentage": 85},
            format="json",
        )
        self.assertEqual(overlap.status_code, 400)

        # Student role blocked
        student_user, _, _ = create_student_account(
            register_number="11999", school_class=self.class_11, division=self.div_a
        )
        self.client.force_authenticate(user=student_user)
        self.assertEqual(self.client.get("/api/examinations/").status_code, 403)
