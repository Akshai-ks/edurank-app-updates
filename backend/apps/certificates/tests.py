"""Tests for Module 11 Part A: ReportLab PDF Certificates, Ownership, and Publication Checks."""

from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.academics.models import AcademicYear, Class, ClassSubject, Division, Subject
from apps.accounts.services import create_teacher_account
from apps.examinations.models import Examination, ExaminationType, ExamSubject
from apps.marks.models import Mark
from apps.notifications.models import NotificationRecipient
from apps.results.services import publish_division_results, unpublish_division_results
from apps.students.services import create_student_record


class CertificateAndPDFTests(TestCase):
    """Verify PDF generation, ownership checks, publication checks, and class reports."""

    def setUp(self):
        self.client = APIClient()
        self.year = AcademicYear.objects.create(
            name="2025-2026", start_date="2025-06-01", end_date="2026-03-31", is_active=True
        )
        self.class_11 = Class.objects.get(name="Class 11")
        self.div_a = Division.objects.get(school_class=self.class_11, name="A")
        self.eng = Subject.objects.create(name="English", code="ENG")
        cs_eng = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.eng
        )
        exam_type = ExaminationType.objects.get(code="ANNUAL")
        self.exam = Examination.objects.create(
            name="Annual 2025",
            academic_year=self.year,
            school_class=self.class_11,
            exam_type=exam_type,
            start_date="2026-02-01",
            end_date="2026-02-15",
        )
        self.exam.divisions.add(self.div_a)
        self.es_eng = ExamSubject.objects.create(examination=self.exam, class_subject=cs_eng, max_marks=100, pass_marks=35)

        self.s1 = create_student_record(
            full_name="Student One", register_number="11001", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        self.s2 = create_student_record(
            full_name="Student Two", register_number="11002", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        Mark.objects.create(student=self.s1, exam_subject=self.es_eng, status="entered", marks_obtained=Decimal("91"))
        Mark.objects.create(student=self.s2, exam_subject=self.es_eng, status="absent", marks_obtained=None)
        self.teacher_user, _ = create_teacher_account(username="cert_teacher", password="TeacherPass123!")

    def test_certificate_generation_ownership_and_pdf_download(self):
        self.client.force_authenticate(user=self.teacher_user)
        # Blocked before publication
        blocked = self.client.post(
            "/api/certificates/generate/",
            {"examination": self.exam.id, "division": self.div_a.id},
            format="json",
        )
        self.assertEqual(blocked.status_code, 400)

        # Publish then generate
        publish_division_results(self.exam, self.div_a, actor=self.teacher_user)
        gen = self.client.post(
            "/api/certificates/generate/",
            {"examination": self.exam.id, "division": self.div_a.id},
            format="json",
        )
        self.assertEqual(gen.status_code, 201)
        self.assertEqual(len(gen.data["data"]), 2)
        cert_s1_id = next(c["id"] for c in gen.data["data"] if c["student"] == self.s1.id)
        cert_s2_id = next(c["id"] for c in gen.data["data"] if c["student"] == self.s2.id)

        # Certificate notification delivered
        self.assertTrue(
            NotificationRecipient.objects.filter(
                student=self.s1, notification__notification_type="certificate_available"
            ).exists()
        )

        # Teacher downloads class-wise PDF report
        cls_rep = self.client.get(f"/api/certificates/class-report/?examination={self.exam.id}&division={self.div_a.id}")
        self.assertEqual(cls_rep.status_code, 200)
        self.assertEqual(cls_rep["Content-Type"], "application/pdf")
        self.assertTrue(cls_rep.content.startswith(b"%PDF-"))

        # Student 1 can download own certificate PDF
        self.client.force_authenticate(user=self.s1.student_profile.user)
        dl1 = self.client.get(f"/api/certificates/{cert_s1_id}/download/")
        self.assertEqual(dl1.status_code, 200)
        self.assertEqual(dl1["Content-Type"], "application/pdf")
        self.assertTrue(dl1.content.startswith(b"%PDF-"))

        # Student 1 CANNOT download Student 2's certificate (IDOR blocked)
        dl2 = self.client.get(f"/api/certificates/{cert_s2_id}/download/")
        self.assertIn(dl2.status_code, (403, 404))

        # Unpublishing blocks certificate download even if certificate exists
        unpublish_division_results(self.exam, self.div_a, actor=self.teacher_user)
        dl1_after_unpub = self.client.get(f"/api/certificates/{cert_s1_id}/download/")
        self.assertIn(dl1_after_unpub.status_code, (403, 404))

    def test_automatic_certificate_availability_preview_and_republish_lock(self):
        from apps.marks.models import Mark

        # 1. Publish results WITHOUT calling /api/certificates/generate/ manually
        publish_division_results(self.exam, self.div_a, actor=self.teacher_user)

        # 2. Student 1 logs in and sees their certificate automatically in /api/certificates/
        self.client.force_authenticate(user=self.s1.student_profile.user)
        list_res = self.client.get("/api/certificates/")
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.data["data"]), 1)
        cert_id = list_res.data["data"][0]["id"]

        # 3. Preview returns full dynamic data matching reference layout
        prev = self.client.get(f"/api/certificates/{cert_id}/preview/")
        self.assertEqual(prev.status_code, 200)
        self.assertEqual(prev.data["data"]["school_name"], "VIVEKODAYAM BHSS, THRISSUR")
        self.assertEqual(prev.data["data"]["student_name"], self.s1.full_name)
        self.assertEqual(prev.data["data"]["register_number"], self.s1.register_number)

        # 4. Download returns valid PDF
        dl = self.client.get(f"/api/certificates/{cert_id}/download/")
        self.assertEqual(dl.status_code, 200)
        self.assertTrue(dl.content.startswith(b"%PDF-"))

        # 5. If marks are updated after publication (needs_republication=True), certificate is locked until republished
        self.client.force_authenticate(user=self.teacher_user)
        m = Mark.objects.filter(student=self.s1, exam_subject__examination=self.exam).first()
        self.client.patch(f"/api/marks/{m.id}/", {"value": "90"}, format="json")

        self.client.force_authenticate(user=self.s1.student_profile.user)
        locked_list = self.client.get("/api/certificates/")
        self.assertEqual(len(locked_list.data["data"]), 0)
        locked_dl = self.client.get(f"/api/certificates/{cert_id}/download/")
        self.assertIn(locked_dl.status_code, (403, 404))

        # 6. Republishing restores certificate availability with updated marks
        publish_division_results(self.exam, self.div_a, actor=self.teacher_user)
        restored_list = self.client.get("/api/certificates/")
        self.assertEqual(len(restored_list.data["data"]), 1)
        restored_prev = self.client.get(f"/api/certificates/{cert_id}/preview/")
        self.assertEqual(restored_prev.status_code, 200)
