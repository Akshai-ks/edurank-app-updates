"""Tests for Module 09: Result Calculation Engine, Flexible Max Marks, Grading, AB, and Blank."""

from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.academics.models import AcademicYear, Class, ClassSubject, Division, Subject
from apps.accounts.services import create_teacher_account
from apps.examinations.models import Examination, ExaminationType, ExamSubject, GradeRule, GradingScale
from apps.marks.models import Mark
from apps.students.services import create_student_record

from .models import ResultPublication, ResultRuleConfig
from .services import calculate_division_results, calculate_student_exam_result


class ResultCalculationTests(TestCase):
    """Verify percentage formula, grade boundaries, 0, AB, blank, and pass/fail rules."""

    def setUp(self):
        self.client = APIClient()
        self.year = AcademicYear.objects.create(
            name="2025-2026", start_date="2025-06-01", end_date="2026-03-31", is_active=True
        )
        self.class_11 = Class.objects.get(name="Class 11")
        self.div_a = Division.objects.get(school_class=self.class_11, name="A")

        self.eng = Subject.objects.create(name="English", code="ENG")
        self.cs = Subject.objects.create(name="Computer Science", code="CS")
        self.math = Subject.objects.create(name="Mathematics", code="MATH")

        self.cs_eng = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.eng
        )
        self.cs_cs = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.cs
        )
        self.cs_math = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.math
        )

        exam_type = ExaminationType.objects.get(code="FIRST_TERM")
        self.default_scale = GradingScale.objects.get(is_default=True)
        self.exam = Examination.objects.create(
            name="Mid Term 2025",
            academic_year=self.year,
            school_class=self.class_11,
            exam_type=exam_type,
            grading_scale=self.default_scale,
            start_date="2025-10-01",
            end_date="2025-10-10",
        )
        self.exam.divisions.add(self.div_a)

        # Different maximum marks: 100, 20, 25 (Total Max = 145)
        self.es_eng = ExamSubject.objects.create(
            examination=self.exam, class_subject=self.cs_eng, max_marks=100, pass_marks=35, is_compulsory=True
        )
        self.es_cs = ExamSubject.objects.create(
            examination=self.exam, class_subject=self.cs_cs, max_marks=20, pass_marks=8, is_compulsory=True
        )
        self.es_math = ExamSubject.objects.create(
            examination=self.exam, class_subject=self.cs_math, max_marks=25, pass_marks=10, is_compulsory=True
        )

        self.s1 = create_student_record(
            full_name="Alice", register_number="11001", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        self.s2 = create_student_record(
            full_name="Bob", register_number="11002", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        self.teacher_user, _ = create_teacher_account(username="res_teacher", password="TeacherPass123!")

    def test_percentage_uses_actual_max_marks_and_grade_boundaries(self):
        # 85/100 + 17/20 + 20/25 = 122 / 145 = 84.14% (Grade A: 80.00-89.99)
        Mark.objects.create(student=self.s1, exam_subject=self.es_eng, status="entered", marks_obtained=Decimal("85"))
        Mark.objects.create(student=self.s1, exam_subject=self.es_cs, status="entered", marks_obtained=Decimal("17"))
        Mark.objects.create(student=self.s1, exam_subject=self.es_math, status="entered", marks_obtained=Decimal("20"))

        res = calculate_student_exam_result(self.s1, self.exam)
        self.assertEqual(res["total_marks_obtained"], 122.0)
        self.assertEqual(res["total_max_marks"], 145.0)
        self.assertEqual(res["percentage"], 84.14)
        self.assertEqual(res["grade"], "A")
        self.assertEqual(res["result_status"], "Pass")
        self.assertTrue(res["is_complete"])

        # Custom grading scale changes grade for same percentage
        custom_scale = GradingScale.objects.create(name="Strict Scale", is_default=False)
        GradeRule.objects.create(grading_scale=custom_scale, grade_name="Distinction", min_percentage=85, max_percentage=100)
        GradeRule.objects.create(grading_scale=custom_scale, grade_name="First Class", min_percentage=60, max_percentage=84.99)
        self.exam.grading_scale = custom_scale
        self.exam.save(update_fields=["grading_scale"])

        res_custom = calculate_student_exam_result(self.s1, self.exam)
        self.assertEqual(res_custom["grade"], "First Class")

    def test_zero_marks_and_absent_rules(self):
        # Zero marks in English (valid numeric 0, fails subject), AB in CS, 20/25 in Math
        Mark.objects.create(student=self.s1, exam_subject=self.es_eng, status="entered", marks_obtained=Decimal("0"))
        Mark.objects.create(student=self.s1, exam_subject=self.es_cs, status="absent", marks_obtained=None)
        Mark.objects.create(student=self.s1, exam_subject=self.es_math, status="entered", marks_obtained=Decimal("20"))

        # Default rule: include_absent_in_max_marks=True -> max = 145, obtained = 20 -> 13.79%
        res = calculate_student_exam_result(self.s1, self.exam)
        self.assertEqual(res["subjects"][0]["display_marks"], "Absent")
        self.assertEqual(res["subjects"][1]["display_marks"], "0")
        self.assertEqual(res["total_marks_obtained"], 20.0)
        self.assertEqual(res["total_max_marks"], 145.0)
        self.assertEqual(res["percentage"], 13.79)
        self.assertEqual(res["result_status"], "Fail")

        # Configurable rule: exclude absent from max marks -> max = 125, obtained = 20 -> 16.00%
        cfg = ResultRuleConfig.objects.create(
            name="Exclude Absent Max",
            is_default=True,
            include_absent_in_max_marks=False,
            absent_fails_subject=True,
        )
        res_excl = calculate_student_exam_result(self.s1, self.exam, rule_config=cfg)
        self.assertEqual(res_excl["total_max_marks"], 125.0)
        self.assertEqual(res_excl["percentage"], 16.0)
        self.assertEqual(res_excl["result_status"], "Fail")

    def test_blank_marks_and_incomplete_compulsory_subjects(self):
        # s1 complete
        Mark.objects.create(student=self.s1, exam_subject=self.es_eng, status="entered", marks_obtained=Decimal("80"))
        Mark.objects.create(student=self.s1, exam_subject=self.es_cs, status="entered", marks_obtained=Decimal("16"))
        Mark.objects.create(student=self.s1, exam_subject=self.es_math, status="entered", marks_obtained=Decimal("20"))

        # s2 has blank/missing Math
        Mark.objects.create(student=self.s2, exam_subject=self.es_eng, status="entered", marks_obtained=Decimal("70"))
        Mark.objects.create(student=self.s2, exam_subject=self.es_cs, status="entered", marks_obtained=Decimal("15"))
        Mark.objects.create(student=self.s2, exam_subject=self.es_math, status="blank", marks_obtained=None)

        div_res = calculate_division_results(self.exam, self.div_a)
        self.assertEqual(div_res["readiness"]["total_students"], 2)
        self.assertEqual(div_res["readiness"]["complete_count"], 1)
        self.assertEqual(div_res["readiness"]["incomplete_count"], 1)
        self.assertFalse(div_res["readiness"]["is_ready_for_publication"])

        s2_res = div_res["results"][1]
        self.assertFalse(s2_res["is_complete"])
        self.assertEqual(s2_res["result_status"], "Incomplete")
        self.assertEqual(s2_res["missing_compulsory_subjects"], ["Mathematics"])

        # Teacher API preview endpoint
        self.client.force_authenticate(user=self.teacher_user)
        api_res = self.client.get(f"/api/results/?examination={self.exam.id}&division={self.div_a.id}")
        self.assertEqual(api_res.status_code, 200)
        self.assertEqual(api_res.data["data"]["readiness"]["incomplete_count"], 1)


class ResultPublicationAndStudentPortalTests(TestCase):
    """Verify publication, unpublication, republication, ownership, and unpublished restrictions."""

    def setUp(self):
        self.client = APIClient()
        self.year = AcademicYear.objects.create(
            name="2025-2026", start_date="2025-06-01", end_date="2026-03-31", is_active=True
        )
        self.class_11 = Class.objects.get(name="Class 11")
        self.div_a = Division.objects.get(school_class=self.class_11, name="A")
        self.eng = Subject.objects.create(name="English", code="ENG")
        self.cs = Subject.objects.create(name="CS", code="CS")

        cs_eng = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.eng
        )
        cs_cs = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.cs
        )

        exam_type = ExaminationType.objects.get(code="FIRST_TERM")
        self.exam = Examination.objects.create(
            name="Terminal 1",
            academic_year=self.year,
            school_class=self.class_11,
            exam_type=exam_type,
            start_date="2025-10-01",
            end_date="2025-10-05",
        )
        self.exam.divisions.add(self.div_a)

        self.es_eng = ExamSubject.objects.create(examination=self.exam, class_subject=cs_eng, max_marks=100, pass_marks=35)
        self.es_cs = ExamSubject.objects.create(examination=self.exam, class_subject=cs_cs, max_marks=20, pass_marks=8)

        self.s1 = create_student_record(
            full_name="Student One", register_number="11001", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        self.s2 = create_student_record(
            full_name="Student Two", register_number="11002", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        self.teacher_user, _ = create_teacher_account(username="pub_teacher", password="TeacherPass123!")

    def test_publish_unpublish_republish_and_student_ownership(self):
        # Enter marks for s1 only (s2 incomplete)
        Mark.objects.create(student=self.s1, exam_subject=self.es_eng, status="entered", marks_obtained=Decimal("80"))
        Mark.objects.create(student=self.s1, exam_subject=self.es_cs, status="entered", marks_obtained=Decimal("18"))

        self.client.force_authenticate(user=self.teacher_user)
        # Publish blocked while s2 has missing marks
        blocked = self.client.post(
            "/api/results/publish/",
            {"examination": self.exam.id, "division": self.div_a.id},
            format="json",
        )
        self.assertEqual(blocked.status_code, 400)

        # Student cannot see unpublished result
        self.client.force_authenticate(user=self.s1.student_profile.user)
        self.assertEqual(self.client.get("/api/results/my-results/").data["data"], [])
        self.assertEqual(
            self.client.get(f"/api/results/my-results/?examination={self.exam.id}").status_code,
            404,
        )
        # Student cannot call publish endpoint
        self.assertEqual(
            self.client.post("/api/results/publish/", {"examination": self.exam.id, "division": self.div_a.id}, format="json").status_code,
            403,
        )

        # Complete s2 marks and publish
        Mark.objects.create(student=self.s2, exam_subject=self.es_eng, status="entered", marks_obtained=Decimal("60"))
        Mark.objects.create(student=self.s2, exam_subject=self.es_cs, status="entered", marks_obtained=Decimal("12"))
        self.client.force_authenticate(user=self.teacher_user)
        pub_res = self.client.post(
            "/api/results/publish/",
            {"examination": self.exam.id, "division": self.div_a.id},
            format="json",
        )
        self.assertEqual(pub_res.status_code, 200)
        self.assertEqual(pub_res.data["data"]["status"], "published")

        # Student sees ONLY their own published result (ignoring any spoofed student_id)
        self.client.force_authenticate(user=self.s1.student_profile.user)
        my_res = self.client.get(f"/api/results/my-results/?student_id={self.s2.id}")
        self.assertEqual(my_res.status_code, 200)
        self.assertEqual(len(my_res.data["data"]), 1)
        self.assertEqual(my_res.data["data"][0]["register_number"], "11001")
        self.assertEqual(my_res.data["data"][0]["total_marks_obtained"], 98.0)

        # Student dashboard shows latest published result
        dash = self.client.get("/api/student/dashboard/")
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(dash.data["data"]["latest_published_result"]["grade"], "A")

        # Modifying published mark flags needs_republication=True
        self.client.force_authenticate(user=self.teacher_user)
        self.client.post(
            "/api/marks/",
            {"student": self.s1.id, "exam_subject": self.es_cs.id, "value": "20"},
            format="json",
        )
        pub_obj = ResultPublication.objects.get(examination=self.exam, division=self.div_a)
        self.assertTrue(pub_obj.needs_republication)

        # Unpublish hides result from student
        unpub = self.client.post(
            "/api/results/unpublish/",
            {"examination": self.exam.id, "division": self.div_a.id},
            format="json",
        )
        self.assertEqual(unpub.status_code, 200)
        self.client.force_authenticate(user=self.s1.student_profile.user)
        self.assertEqual(self.client.get("/api/results/my-results/").data["data"], [])

        # Republish exposes updated mark (80 + 20 = 100 / 120)
        self.client.force_authenticate(user=self.teacher_user)
        repub = self.client.post(
            "/api/results/publish/",
            {"examination": self.exam.id, "division": self.div_a.id},
            format="json",
        )
        self.assertEqual(repub.status_code, 200)
        self.assertTrue(repub.data["data"]["is_republish"])

        self.client.force_authenticate(user=self.s1.student_profile.user)
        updated_res = self.client.get("/api/results/my-results/")
        self.assertEqual(updated_res.data["data"][0]["total_marks_obtained"], 100.0)

        # Performance API: returns percentage comparisons and personal progress with zero peer PII
        perf = self.client.get("/api/results/my-performance/")
        self.assertEqual(perf.status_code, 200)
        perf_data = perf.data["data"]
        self.assertEqual(len(perf_data["subject_comparisons"]), 2)
        self.assertEqual(len(perf_data["personal_progress"]), 1)
        # Ensure CS (20/20 = 100%) and English (80/100 = 80%) are in percentages
        cs_comp = next(c for c in perf_data["subject_comparisons"] if c["subject_code"] == "CS")
        self.assertEqual(cs_comp["your_marks_percentage"], 100.0)
        self.assertEqual(cs_comp["division_highest_percentage"], 100.0)
        self.assertEqual(cs_comp["class_average_percentage"], 80.0)
        # Ensure no other student's name or register number appears anywhere in the payload
        serialized = str(perf_data)
        self.assertNotIn("Student Two", serialized)
        self.assertNotIn("11002", serialized)

    def test_student_my_subjects_shows_only_selected_subjects_without_marks(self):
        from apps.academics.models import ClassSubject, Subject
        from apps.examinations.models import ExamSubject

        # Add an optional subject (is_compulsory=False) that only s1 takes, not s2
        bio = Subject.objects.create(name="Biology", code="BIO")
        cs_bio = ClassSubject.objects.create(
            academic_year=self.year,
            school_class=self.class_11,
            division=self.div_a,
            subject=bio,
        )
        es_bio = ExamSubject.objects.create(
            examination=self.exam,
            class_subject=cs_bio,
            max_marks=50,
            pass_marks=20,
            is_compulsory=False,
        )

        # Enter compulsory marks for both s1 & s2, and optional Biology ONLY for s1
        self.client.force_authenticate(user=self.teacher_user)
        for stu in (self.s1, self.s2):
            self.client.post(
                "/api/marks/",
                {"student": stu.id, "exam_subject": self.es_eng.id, "value": "80"},
                format="json",
            )
            self.client.post(
                "/api/marks/",
                {"student": stu.id, "exam_subject": self.es_cs.id, "value": "15"},
                format="json",
            )
        self.client.post(
            "/api/marks/",
            {"student": self.s1.id, "exam_subject": es_bio.id, "value": "42"},
            format="json",
        )
        self.assertEqual(
            self.client.post(
                "/api/results/publish/",
                {"examination": self.exam.id, "division": self.div_a.id},
                format="json",
            ).status_code,
            200,
        )

        # Student 1 sees English, CS, and Biology
        self.client.force_authenticate(user=self.s1.student_profile.user)
        res1 = self.client.get("/api/results/my-subjects/")
        self.assertEqual(res1.status_code, 200)
        subj_list_1 = res1.data["data"][0]["subjects"]
        names_1 = {s["subject_name"] for s in subj_list_1}
        self.assertEqual(names_1, {"English", "CS", "Biology"})
        # Ensure NO marks, grades, percentages, or pass/fail fields are exposed
        for s in subj_list_1:
            self.assertEqual(set(s.keys()), {"subject_id", "subject_name", "subject_code"})

        # Student 2 does NOT see Biology
        self.client.force_authenticate(user=self.s2.student_profile.user)
        res2 = self.client.get("/api/results/my-subjects/")
        self.assertEqual(res2.status_code, 200)
        names_2 = {s["subject_name"] for s in res2.data["data"][0]["subjects"]}
        self.assertEqual(names_2, {"English", "CS"})
