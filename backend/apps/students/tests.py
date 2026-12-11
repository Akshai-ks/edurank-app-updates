"""Tests for Module 05: Student Management, Permanent Deletion, and Excel Import."""

from io import BytesIO

import openpyxl
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from apps.academics.models import AcademicYear, Class, Division
from apps.accounts.models import StudentProfile
from apps.accounts.services import create_teacher_account
from apps.activity_logs.models import ActivityLog

from .models import Student, StudentEnrollment

User = get_user_model()


def _make_excel_file(rows, filename="students.xlsx"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Student Name", "Register Number", "Class", "Division", "Date of Birth", "Phone", "Email"])
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return SimpleUploadedFile(
        filename,
        buf.read(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


class StudentManagementAndImportTests(TestCase):
    """Verify student CRUD, account linking, deletion logging, filtering, pagination, and Excel import."""

    def setUp(self):
        self.client = APIClient()
        self.year_2025 = AcademicYear.objects.create(
            name="2025-2026",
            start_date="2025-06-01",
            end_date="2026-03-31",
            is_active=True,
        )
        self.year_2026 = AcademicYear.objects.create(
            name="2026-2027",
            start_date="2026-06-01",
            end_date="2027-03-31",
            is_active=False,
        )
        self.class_11 = Class.objects.get(name="Class 11")
        self.class_12 = Class.objects.get(name="Class 12")
        self.div_11a = Division.objects.get(school_class=self.class_11, name="A")
        self.div_11b = Division.objects.get(school_class=self.class_11, name="B")
        self.div_12a = Division.objects.get(school_class=self.class_12, name="A")

        self.teacher_user, _ = create_teacher_account(
            username="student_mgr_teacher",
            password="TeacherPass123!",
        )
        self.client.force_authenticate(user=self.teacher_user)

    def test_create_update_duplicate_and_history_preservation(self):
        res = self.client.post(
            "/api/students/",
            {
                "full_name": "Aarav Sharma",
                "register_number": "11001",
                "school_class": self.class_11.id,
                "division": self.div_11a.id,
                "academic_year": self.year_2025.id,
                "date_of_birth": "2009-05-14",
                "gender": "male",
                "email": "aarav@student.edu",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        payload = res.data["data"]
        self.assertNotIn("temporary_password", payload)
        self.assertNotIn("password", payload)
        self.assertTrue(payload["must_change_password"])

        # Linked user & profile created
        profile = StudentProfile.objects.get(
            school_class=self.class_11, division=self.div_11a, register_number="11001"
        )
        self.assertIsNotNone(profile.user_id)

        # Duplicate register number rejected
        dup = self.client.post(
            "/api/students/",
            {
                "full_name": "Another Student",
                "register_number": "11001",
                "school_class": self.class_11.id,
                "division": self.div_11a.id,
                "academic_year": self.year_2025.id,
            },
            format="json",
        )
        self.assertEqual(dup.status_code, 400)

        # Promote to 2026-2027 & update register number safely
        student_id = payload["id"]
        upd = self.client.put(
            f"/api/students/{student_id}/",
            {
                "full_name": "Aarav Sharma",
                "register_number": "12001",
                "school_class": self.class_12.id,
                "division": self.div_12a.id,
                "academic_year": self.year_2026.id,
            },
            format="json",
        )
        self.assertEqual(upd.status_code, 200)
        self.assertTrue(
            StudentProfile.objects.filter(
                school_class=self.class_12, division=self.div_12a, register_number="12001"
            ).exists()
        )
        self.assertFalse(StudentProfile.objects.filter(register_number="11001").exists())
        self.assertEqual(StudentEnrollment.objects.filter(student_id=student_id).count(), 2)

    def test_search_filter_pagination_and_student_role_blocked(self):
        created_ids = []
        for idx in range(1, 6):
            r = self.client.post(
                "/api/students/",
                {
                    "full_name": f"Student {idx}",
                    "register_number": f"REG0{idx}",
                    "school_class": self.class_11.id,
                    "division": self.div_11a.id if idx <= 3 else self.div_11b.id,
                    "academic_year": self.year_2025.id,
                },
                format="json",
            )
            created_ids.append(r.data["data"]["id"])

        # Pagination
        p1 = self.client.get("/api/students/?page=1&page_size=2")
        self.assertEqual(p1.status_code, 200)
        self.assertEqual(len(p1.data["data"]), 2)
        self.assertEqual(p1.data["meta"]["count"], 5)
        self.assertEqual(p1.data["meta"]["total_pages"], 3)

        # Filter by division
        div_b = self.client.get(f"/api/students/?division={self.div_11b.id}")
        self.assertEqual(len(div_b.data["data"]), 2)

        # Search by register number
        search = self.client.get("/api/students/?search=REG03")
        self.assertEqual(len(search.data["data"]), 1)
        self.assertEqual(search.data["data"][0]["register_number"], "REG03")

        # Student role cannot access /api/students/
        student_user = StudentProfile.objects.get(register_number="REG01").user
        self.client.force_authenticate(user=student_user)
        self.assertEqual(self.client.get("/api/students/").status_code, 403)

    def test_bulk_and_class_permanent_deletion_logs_activity(self):
        ids = []
        for idx in range(1, 5):
            r = self.client.post(
                "/api/students/",
                {
                    "full_name": f"Del Student {idx}",
                    "register_number": f"DEL0{idx}",
                    "school_class": self.class_11.id,
                    "division": self.div_11a.id if idx <= 2 else self.div_11b.id,
                    "academic_year": self.year_2025.id,
                },
                format="json",
            )
            ids.append(r.data["data"]["id"])

        # Bulk delete first 2
        bulk_res = self.client.post(
            "/api/students/bulk-delete/",
            {"student_ids": ids[:2]},
            format="json",
        )
        self.assertEqual(bulk_res.status_code, 200)
        self.assertEqual(bulk_res.data["data"]["deleted_count"], 2)
        self.assertFalse(User.objects.filter(username="DEL01").exists())
        self.assertTrue(ActivityLog.objects.filter(action="students_bulk_deleted").exists())

        # Class/division delete remaining 2 in Division B
        cls_res = self.client.post(
            "/api/students/class-delete/",
            {"school_class": self.class_11.id, "division": self.div_11b.id},
            format="json",
        )
        self.assertEqual(cls_res.status_code, 200)
        self.assertEqual(cls_res.data["data"]["deleted_count"], 2)
        self.assertEqual(Student.objects.count(), 0)
        self.assertTrue(ActivityLog.objects.filter(action="students_class_deleted").exists())

    def test_excel_template_preview_transaction_and_error_report(self):
        # Download template
        tpl = self.client.get(f"/api/students/template/?school_class={self.class_11.id}&division={self.div_11a.id}")
        self.assertEqual(tpl.status_code, 200)
        self.assertIn("spreadsheetml", tpl["Content-Type"])

        # Invalid file extension rejected
        bad_file = SimpleUploadedFile("bad.txt", b"not excel", content_type="text/plain")
        bad_res = self.client.post("/api/students/import/", {"file": bad_file, "mode": "preview"})
        self.assertEqual(bad_res.status_code, 400)

        # Mixed valid + invalid Excel
        mixed_file = _make_excel_file([
            ["Valid Student", "IMP01", "Class 11", "A", "2009-01-15", "9876543210", "valid@school.edu"],
            ["", "IMP02", "Class 11", "A", "bad-date", "", "not-an-email"],
        ])
        prev = self.client.post(
            "/api/students/import/",
            {"file": mixed_file, "mode": "preview", "academic_year": self.year_2025.id},
        )
        self.assertEqual(prev.status_code, 200)
        self.assertEqual(prev.data["data"]["valid_count"], 1)
        self.assertEqual(prev.data["data"]["invalid_count"], 1)

        # Confirm with invalid rows must abort entire transaction (0 imported)
        mixed_file.seek(0)
        abort_res = self.client.post(
            "/api/students/import/",
            {"file": mixed_file, "mode": "confirm", "academic_year": self.year_2025.id},
        )
        self.assertEqual(abort_res.status_code, 400)
        self.assertEqual(Student.objects.count(), 0)

        # Error report download
        err_rep = self.client.post(
            "/api/students/import-errors/",
            {"invalid_rows": prev.data["data"]["invalid_rows"]},
            format="json",
        )
        self.assertEqual(err_rep.status_code, 200)
        self.assertIn("spreadsheetml", err_rep["Content-Type"])

        # Clean valid Excel confirms atomically and creates linked accounts
        clean_file = _make_excel_file([
            ["Student One", "IMP10", "Class 11", "A", "2009-02-10", "9000000001", "one@school.edu"],
            ["Student Two", "IMP11", "Class 11", "B", "2009-03-11", "9000000002", "two@school.edu"],
        ])
        ok_res = self.client.post(
            "/api/students/import/",
            {"file": clean_file, "mode": "confirm", "academic_year": self.year_2025.id},
        )
        self.assertEqual(ok_res.status_code, 201)
        self.assertEqual(ok_res.data["data"]["imported_count"], 2)
        self.assertEqual(Student.objects.count(), 2)
        self.assertTrue(StudentProfile.objects.filter(register_number="IMP10").exists())
        self.assertTrue(StudentProfile.objects.filter(register_number="IMP11").exists())

    def test_simple_two_column_student_excel_template_and_import(self):
        tpl = self.client.get(
            f"/api/students/template/?school_class={self.class_11.id}&division={self.div_11a.id}&simple=true"
        )
        self.assertEqual(tpl.status_code, 200)
        wb = openpyxl.load_workbook(BytesIO(tpl.content))
        ws = wb.active
        self.assertEqual([ws.cell(row=1, column=1).value, ws.cell(row=1, column=2).value], ["Student Name", "Register Number"])

        ws.append(["Simple Student 1", "SIM01"])
        ws.append(["Simple Student 2", "SIM01"])  # duplicate register number
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        bad_simple = SimpleUploadedFile(
            "simple_dup.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        prev = self.client.post(
            "/api/students/import/",
            {
                "file": bad_simple,
                "school_class": self.class_11.id,
                "division": self.div_11a.id,
                "academic_year": self.year_2025.id,
                "mode": "preview",
            },
        )
        self.assertEqual(prev.status_code, 200)
        self.assertEqual(prev.data["data"]["valid_count"], 1)
        self.assertEqual(prev.data["data"]["invalid_count"], 1)

        # Clean 2-column upload
        wb2 = openpyxl.load_workbook(BytesIO(tpl.content))
        wb2.active.append(["Simple Student 1", "SIM01"])
        buf2 = BytesIO()
        wb2.save(buf2)
        buf2.seek(0)
        good_simple = SimpleUploadedFile(
            "simple_ok.xlsx",
            buf2.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        ok = self.client.post(
            "/api/students/import/",
            {
                "file": good_simple,
                "school_class": self.class_11.id,
                "division": self.div_11a.id,
                "academic_year": self.year_2025.id,
                "mode": "confirm",
            },
        )
        self.assertEqual(ok.status_code, 201)
        self.assertTrue(Student.objects.filter(register_number="SIM01", division=self.div_11a).exists())

    def test_division_scoped_register_number_crud_excel_login_and_isolation(self):
        div_11d, _ = Division.objects.get_or_create(school_class=self.class_11, name="D")

        # 1-3. Add register number 101 to 11 D and 11 A — both succeed
        res_d = self.client.post(
            "/api/students/",
            {
                "full_name": "Student 11D",
                "register_number": "101",
                "school_class": self.class_11.id,
                "division": div_11d.id,
                "academic_year": self.year_2025.id,
            },
            format="json",
        )
        self.assertEqual(res_d.status_code, 201)
        stu_11d_id = res_d.data["data"]["id"]

        res_a = self.client.post(
            "/api/students/",
            {
                "full_name": "Student 11A",
                "register_number": "101",
                "school_class": self.class_11.id,
                "division": self.div_11a.id,
                "academic_year": self.year_2025.id,
            },
            format="json",
        )
        self.assertEqual(res_a.status_code, 201)
        stu_11a_id = res_a.data["data"]["id"]

        # 4-5. Adding register number 101 again to 11 D is rejected as duplicate
        dup_d = self.client.post(
            "/api/students/",
            {
                "full_name": "Duplicate 11D",
                "register_number": "101",
                "school_class": self.class_11.id,
                "division": div_11d.id,
                "academic_year": self.year_2025.id,
            },
            format="json",
        )
        self.assertEqual(dup_d.status_code, 400)

        # 6-7. Delete 101 from 11 D; 101 in 11 A remains unaffected
        del_d = self.client.delete(f"/api/students/{stu_11d_id}/")
        self.assertEqual(del_d.status_code, 200)
        self.assertFalse(Student.objects.filter(pk=stu_11d_id).exists())
        self.assertTrue(Student.objects.filter(pk=stu_11a_id, division=self.div_11a).exists())

        # 8. Upload Excel into 11 D with register number 101 (already exists in 11 A)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Student Name", "Register Number"])
        ws.append(["Excel Student 11D", "101"])
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        excel_file = SimpleUploadedFile(
            "11d_students.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        imp = self.client.post(
            "/api/students/import/",
            {
                "file": excel_file,
                "school_class": self.class_11.id,
                "division": div_11d.id,
                "academic_year": self.year_2025.id,
                "mode": "confirm",
            },
        )
        self.assertEqual(imp.status_code, 201)
        stu_11d = Student.objects.get(register_number="101", division=div_11d)
        self.assertEqual(stu_11d.full_name, "Excel Student 11D")

        # 9-10. Student login uses (class_id, division_id, register_number, password)
        self.client.force_authenticate(user=None)
        login_d = self.client.post(
            "/api/auth/student/login/",
            {
                "class_id": self.class_11.id,
                "division_id": div_11d.id,
                "register_number": "101",
                "password": "101@101",
            },
            format="json",
        )
        self.assertEqual(login_d.status_code, 200)
        self.assertEqual(login_d.data["data"]["user"]["division"], div_11d.id)
        self.assertEqual(login_d.data["data"]["user"]["full_name"], "Excel Student 11D")

        # Verify dashboard returns only 11 D student's data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_d.data['data']['access']}")
        dash_d = self.client.get("/api/student/dashboard/")
        self.assertEqual(dash_d.status_code, 200)
        self.assertEqual(dash_d.data["data"]["student"]["full_name"], "Excel Student 11D")
        self.assertEqual(dash_d.data["data"]["student"]["division"], "D")

        # Login with 11 A + 101 authenticates the 11 A student, not 11 D
        self.client.credentials()
        login_a = self.client.post(
            "/api/auth/student/login/",
            {
                "class_id": self.class_11.id,
                "division_id": self.div_11a.id,
                "register_number": "101",
                "password": "101@101",
            },
            format="json",
        )
        self.assertEqual(login_a.status_code, 200)
        self.assertEqual(login_a.data["data"]["user"]["division"], self.div_11a.id)
        self.assertEqual(login_a.data["data"]["user"]["full_name"], "Student 11A")

    def test_delete_all_students_and_delete_all_marks_division_isolation(self):
        from decimal import Decimal
        from django.core.files.base import ContentFile
        from PIL import Image
        from apps.academics.models import ClassSubject, Subject
        from apps.certificates.models import Certificate
        from apps.examinations.models import ExamSubject, Examination, ExaminationType
        from apps.marks.models import Mark
        from apps.notifications.models import Notification, NotificationRecipient
        from apps.results.models import ResultPublication
        from apps.students.services import create_student_record

        div_11d, _ = Division.objects.get_or_create(school_class=self.class_11, name="D")

        stu_d = create_student_record(
            full_name="Student 11D",
            register_number="201",
            school_class=self.class_11,
            division=div_11d,
            academic_year=self.year_2025,
            actor=self.teacher_user,
        )
        stu_a = create_student_record(
            full_name="Student 11A",
            register_number="201",
            school_class=self.class_11,
            division=self.div_11a,
            academic_year=self.year_2025,
            actor=self.teacher_user,
        )
        stu_12a = create_student_record(
            full_name="Student 12A",
            register_number="201",
            school_class=self.class_12,
            division=self.div_12a,
            academic_year=self.year_2025,
            actor=self.teacher_user,
        )

        # Attach a photo file to 11D student
        img_buf = BytesIO()
        Image.new("RGB", (32, 32), color=(16, 44, 84)).save(img_buf, format="PNG")
        stu_d.photo.save("test_11d_photo.png", ContentFile(img_buf.getvalue()), save=True)
        photo_name = stu_d.photo.name
        photo_storage = stu_d.photo.storage
        self.assertTrue(photo_storage.exists(photo_name))

        # Create exam, subjects, marks, published results, certificates, and notifications
        exam_type, _ = ExaminationType.objects.get_or_create(name="Term 1", defaults={"code": "T1"})
        exam_11 = Examination.objects.create(
            name="Midterm 11",
            academic_year=self.year_2025,
            school_class=self.class_11,
            exam_type=exam_type,
            start_date="2025-09-01",
            end_date="2025-09-10",
        )
        subj, _ = Subject.objects.get_or_create(code="ENG101", defaults={"name": "English"})
        cs_d = ClassSubject.objects.create(
            academic_year=self.year_2025, school_class=self.class_11, division=div_11d, subject=subj
        )
        cs_a = ClassSubject.objects.create(
            academic_year=self.year_2025, school_class=self.class_11, division=self.div_11a, subject=subj
        )
        es_d = ExamSubject.objects.create(examination=exam_11, class_subject=cs_d, max_marks=Decimal("100"), pass_marks=Decimal("35"))
        es_a = ExamSubject.objects.create(examination=exam_11, class_subject=cs_a, max_marks=Decimal("100"), pass_marks=Decimal("35"))

        Mark.objects.create(student=stu_d, exam_subject=es_d, status="entered", marks_obtained=Decimal("88"))
        Mark.objects.create(student=stu_a, exam_subject=es_a, status="entered", marks_obtained=Decimal("92"))

        ResultPublication.objects.create(examination=exam_11, division=div_11d, status="published")
        ResultPublication.objects.create(examination=exam_11, division=self.div_11a, status="published")
        Certificate.objects.create(student=stu_d, examination=exam_11, division=div_11d, certificate_number="CERT-11D-1")
        Certificate.objects.create(student=stu_a, examination=exam_11, division=self.div_11a, certificate_number="CERT-11A-1")

        # --- TEST OPTION 2: DELETE ALL MARKS IN 11 D ---
        self.client.force_authenticate(user=self.teacher_user)
        marks_imp = self.client.get(
            f"/api/marks/division-delete-impact/?school_class={self.class_11.id}&division={div_11d.id}&examination={exam_11.id}"
        )
        self.assertEqual(marks_imp.status_code, 200)
        self.assertEqual(marks_imp.data["data"]["marks_count"], 1)

        del_marks = self.client.post(
            "/api/marks/division-delete/",
            {"school_class": self.class_11.id, "division": div_11d.id, "examination": exam_11.id},
            format="json",
        )
        self.assertEqual(del_marks.status_code, 200)
        self.assertEqual(del_marks.data["data"]["deleted_count"], 1)

        # 11 D marks & certificates removed, publication unpublished; 11 D student account preserved
        self.assertEqual(Mark.objects.filter(student=stu_d).count(), 0)
        self.assertEqual(Certificate.objects.filter(student=stu_d).count(), 0)
        self.assertEqual(ResultPublication.objects.get(examination=exam_11, division=div_11d).status, "unpublished")
        self.assertTrue(Student.objects.filter(pk=stu_d.id).exists())

        # 11 A marks, certificates, and published result remain intact
        self.assertEqual(Mark.objects.filter(student=stu_a).count(), 1)
        self.assertEqual(Certificate.objects.filter(student=stu_a).count(), 1)
        self.assertEqual(ResultPublication.objects.get(examination=exam_11, division=self.div_11a).status, "published")

        # Deleted marks cannot appear in 11 D student's results
        self.client.force_authenticate(user=stu_d.student_profile.user)
        stu_res = self.client.get("/api/results/my-results/")
        self.assertEqual(stu_res.status_code, 200)
        self.assertEqual(stu_res.data["data"], [])

        # --- TEST OPTION 1: DELETE ALL STUDENTS IN 11 D ---
        notif = Notification.objects.create(
            title="Private Notice", message="Test", target_type="student", target_student=stu_d
        )
        NotificationRecipient.objects.create(notification=notif, student=stu_d)

        self.client.force_authenticate(user=self.teacher_user)
        stu_imp = self.client.get(
            f"/api/students/class-delete-impact/?school_class={self.class_11.id}&division={div_11d.id}"
        )
        self.assertEqual(stu_imp.status_code, 200)
        self.assertEqual(stu_imp.data["data"]["students_count"], 1)

        # Confirm_text validation rejects wrong text
        bad_del = self.client.post(
            "/api/students/class-delete/",
            {"school_class": self.class_11.id, "division": div_11d.id, "confirm_text": "NO"},
            format="json",
        )
        self.assertEqual(bad_del.status_code, 400)

        # Execute Delete All Students in 11 D
        with self.captureOnCommitCallbacks(execute=True):
            del_stu = self.client.post(
                "/api/students/class-delete/",
                {"school_class": self.class_11.id, "division": div_11d.id, "confirm_text": "DELETE"},
                format="json",
            )
        self.assertEqual(del_stu.status_code, 200)
        self.assertEqual(del_stu.data["data"]["deleted_count"], 1)

        # 11 D student, profile, user, targeted notification, and photo file are gone
        self.assertFalse(Student.objects.filter(pk=stu_d.id).exists())
        self.assertFalse(StudentProfile.objects.filter(school_class=self.class_11, division=div_11d).exists())
        self.assertFalse(Notification.objects.filter(pk=notif.id).exists())
        self.assertFalse(photo_storage.exists(photo_name))

        # 11 A, 12 A, and teacher account remain completely untouched
        self.assertTrue(Student.objects.filter(pk=stu_a.id).exists())
        self.assertTrue(Student.objects.filter(pk=stu_12a.id).exists())
        self.assertTrue(User.objects.filter(pk=self.teacher_user.id).exists())
        self.assertTrue(ActivityLog.objects.filter(action="marks_division_deleted").exists())
        self.assertTrue(ActivityLog.objects.filter(action="students_class_deleted").exists())
