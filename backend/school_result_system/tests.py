"""Foundation tests for project configuration, app registration, and health endpoint."""

from decimal import Decimal

from django.apps import apps
from django.test import TestCase
from rest_framework.test import APIClient

from apps.academics.models import AcademicYear, Class, ClassSubject, Division, Subject
from apps.accounts.services import create_student_account, create_teacher_account
from apps.examinations.models import Examination, ExaminationType, ExamSubject
from apps.marks.models import Mark
from apps.students.services import create_student_record


class FoundationHealthTests(TestCase):
    """Verify project foundation, registered apps, and /api/health/."""

    EXPECTED_APPS = [
        "apps.accounts",
        "apps.students",
        "apps.academics",
        "apps.examinations",
        "apps.marks",
        "apps.results",
        "apps.notifications",
        "apps.certificates",
        "apps.activity_logs",
    ]

    def test_all_modular_apps_registered(self):
        installed = {cfg.name for cfg in apps.get_app_configs()}
        for app_name in self.EXPECTED_APPS:
            self.assertIn(app_name, installed)

    def test_health_endpoint_returns_ok(self):
        client = APIClient()
        response = client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["data"]["status"], "ok")
        self.assertEqual(payload["data"]["database"], "connected")
        self.assertEqual(payload["data"]["registered_apps"], self.EXPECTED_APPS)

    def test_cors_headers_present_for_localhost_origin(self):
        client = APIClient()
        response = client.get(
            "/api/health/",
            HTTP_ORIGIN="http://127.0.0.1:5500",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://127.0.0.1:5500",
        )


class TeacherDashboardTests(TestCase):
    """Verify Teacher Dashboard API returns real database counts and enforces teacher auth."""

    def test_dashboard_requires_teacher_authentication(self):
        client = APIClient()
        self.assertEqual(client.get("/api/teacher/dashboard/").status_code, 401)

        class_11 = Class.objects.get(name="Class 11")
        div_a = Division.objects.get(school_class=class_11, name="A")
        student_user, _, _ = create_student_account(
            register_number="11050",
            school_class=class_11,
            division=div_a,
        )
        client.force_authenticate(user=student_user)
        self.assertEqual(client.get("/api/teacher/dashboard/").status_code, 403)

    def test_dashboard_returns_real_database_counts(self):
        year = AcademicYear.objects.create(
            name="2025-2026",
            start_date="2025-06-01",
            end_date="2026-03-31",
            is_active=True,
        )
        class_11 = Class.objects.get(name="Class 11")
        div_a = Division.objects.get(school_class=class_11, name="A")
        create_student_record(
            full_name="Dashboard Student",
            register_number="11051",
            school_class=class_11,
            division=div_a,
            academic_year=year,
        )

        teacher_user, _ = create_teacher_account(
            username="dash_teacher",
            password="TeacherPass123!",
        )
        client = APIClient()
        client.force_authenticate(user=teacher_user)

        res = client.get("/api/teacher/dashboard/")
        self.assertEqual(res.status_code, 200)
        data = res.data["data"]
        self.assertEqual(data["active_academic_year"]["name"], "2025-2026")
        self.assertEqual(data["stats"]["total_classes"], 2)
        self.assertEqual(data["stats"]["total_divisions"], 12)
        self.assertEqual(data["stats"]["total_students"], 1)
        self.assertEqual(data["stats"]["total_examinations"], 0)
        self.assertEqual(data["stats"]["published_results"], 0)
        self.assertEqual(data["stats"]["draft_results"], 0)
        self.assertEqual(len(data["recent_activities"]), 1)
        self.assertEqual(data["recent_announcements"], [])

        # Class dashboard summary endpoint
        cls_dash = client.get(f"/api/teacher/class-dashboard/?school_class={class_11.id}&division={div_a.id}")
        self.assertEqual(cls_dash.status_code, 200)
        self.assertEqual(cls_dash.data["data"]["student_count"], 1)
        self.assertEqual(cls_dash.data["data"]["division"]["name"], "A")


class EndToEndIntegrationTests(TestCase):
    """End-to-end workflow test across all 9 Django apps and simultaneous student reads."""

    def test_full_academic_lifecycle_and_simultaneous_student_access(self):
        client = APIClient()
        teacher_user, _ = create_teacher_account(username="e2e_teacher", password="TeacherPass123!")
        client.force_authenticate(user=teacher_user)

        year = AcademicYear.objects.create(
            name="2025-2026", start_date="2025-06-01", end_date="2026-03-31", is_active=True
        )
        cls11 = Class.objects.get(name="Class 11")
        div_a = Division.objects.get(school_class=cls11, name="A")
        eng = Subject.objects.create(name="English", code="ENG")
        cs = Subject.objects.create(name="Computer Science", code="CS")
        cs_eng = ClassSubject.objects.create(academic_year=year, school_class=cls11, division=div_a, subject=eng)
        cs_cs = ClassSubject.objects.create(academic_year=year, school_class=cls11, division=div_a, subject=cs)

        students = [
            create_student_record(
                full_name=f"E2E Student {i}",
                register_number=f"E2E0{i}",
                school_class=cls11,
                division=div_a,
                academic_year=year,
            )
            for i in range(1, 6)
        ]

        exam_type = ExaminationType.objects.get(code="FIRST_TERM")
        exam = Examination.objects.create(
            name="E2E Terminal",
            academic_year=year,
            school_class=cls11,
            exam_type=exam_type,
            start_date="2025-10-01",
            end_date="2025-10-10",
        )
        exam.divisions.add(div_a)
        es_eng = ExamSubject.objects.create(examination=exam, class_subject=cs_eng, max_marks=100, pass_marks=35)
        es_cs = ExamSubject.objects.create(examination=exam, class_subject=cs_cs, max_marks=20, pass_marks=8)

        for idx, stu in enumerate(students, start=1):
            Mark.objects.create(student=stu, exam_subject=es_eng, status="entered", marks_obtained=Decimal(70 + idx * 5))
            Mark.objects.create(student=stu, exam_subject=es_cs, status="entered", marks_obtained=Decimal(14 + idx))

        # Publish & generate certificates
        self.assertEqual(
            client.post("/api/results/publish/", {"examination": exam.id, "division": div_a.id}, format="json").status_code,
            200,
        )
        self.assertEqual(
            client.post("/api/certificates/generate/", {"examination": exam.id, "division": div_a.id}, format="json").status_code,
            201,
        )

        # Simulate simultaneous student reads across all 5 students
        for stu in students:
            stu_client = APIClient()
            stu_client.force_authenticate(user=stu.student_profile.user)
            self.assertEqual(stu_client.get("/api/student/dashboard/").status_code, 200)
            self.assertEqual(stu_client.get("/api/results/my-results/").status_code, 200)
            self.assertEqual(stu_client.get("/api/results/my-performance/").status_code, 200)
            certs = stu_client.get("/api/certificates/").data["data"]
            self.assertEqual(len(certs), 1)
            dl = stu_client.get(f"/api/certificates/{certs[0]['id']}/download/")
            self.assertEqual(dl.status_code, 200)
            self.assertTrue(dl.content.startswith(b"%PDF-"))

    def test_redesigned_teacher_portal_full_acceptance_workflow(self):
        client = APIClient()
        teacher_user, _ = create_teacher_account(username="acc_teacher", password="TeacherPass123!")

        # 1. Teacher Login
        login_res = client.post(
            "/api/auth/teacher/login/",
            {"username": "acc_teacher", "password": "TeacherPass123!"},
            format="json",
        )
        self.assertEqual(login_res.status_code, 200)
        client.credentials(HTTP_AUTHORIZATION=f"Token {login_res.data['data']['token']}")

        # 2. Common Class Selection & Class 11 A Dashboard
        year = AcademicYear.objects.create(
            name="2025-2026", start_date="2025-06-01", end_date="2026-03-31", is_active=True
        )
        cls11 = Class.objects.get(name="Class 11")
        div_a = Division.objects.get(school_class=cls11, name="A")
        dash = client.get(f"/api/teacher/class-dashboard/?school_class={cls11.id}&division={div_a.id}")
        self.assertEqual(dash.status_code, 200)

        # 3. Create Student using ONLY Name and Register Number (+ class/div/year)
        stu_res = client.post(
            "/api/students/",
            {
                "full_name": "Acceptance Student",
                "register_number": "ACC101",
                "school_class": cls11.id,
                "division": div_a.id,
                "academic_year": year.id,
            },
            format="json",
        )
        self.assertEqual(stu_res.status_code, 201)
        stu_id = stu_res.data["data"]["id"]

        # 4. Create Examination, Assign Subject, Configure Out of 80 Marks
        math = Subject.objects.create(name="Mathematics", code="MATH")
        cs_math = ClassSubject.objects.create(
            academic_year=year, school_class=cls11, division=div_a, subject=math
        )
        exam_type = ExaminationType.objects.get(code="FIRST_TERM")
        exam_res = client.post(
            "/api/examinations/",
            {
                "name": "First Terminal 2025",
                "academic_year": year.id,
                "school_class": cls11.id,
                "divisions": [div_a.id],
                "exam_type": exam_type.id,
                "start_date": "2025-10-01",
                "end_date": "2025-10-05",
            },
            format="json",
        )
        self.assertEqual(exam_res.status_code, 201)
        exam_id = exam_res.data["data"]["id"]

        es_res = client.post(
            "/api/exam-subjects/",
            {"examination": exam_id, "class_subject": cs_math.id, "max_marks": 80, "pass_marks": 30},
            format="json",
        )
        self.assertEqual(es_res.status_code, 201)
        es_id = es_res.data["data"]["id"]

        # 5. Enter Marks Manually
        mark_res = client.post(
            "/api/marks/",
            {"exam_subject": es_id, "entries": [{"student": stu_id, "value": "64"}]},
            format="json",
        )
        self.assertEqual(mark_res.status_code, 201)
        mark_id = mark_res.data["data"][0]["id"]

        # 6. Preview & Publish Results
        prev_res = client.get(f"/api/results/?examination={exam_id}&division={div_a.id}")
        self.assertEqual(prev_res.status_code, 200)
        self.assertEqual(prev_res.data["data"]["results"][0]["percentage"], 80.0)

        pub_res = client.post(
            "/api/results/publish/",
            {"examination": exam_id, "division": div_a.id},
            format="json",
        )
        self.assertEqual(pub_res.status_code, 200)

        # 7. Edit Mark -> Triggers Republication, Unpublish & Republish
        upd_mark = client.put(f"/api/marks/{mark_id}/", {"value": "72"}, format="json")
        self.assertEqual(upd_mark.status_code, 200)
        self.assertEqual(
            client.post("/api/results/unpublish/", {"examination": exam_id, "division": div_a.id}, format="json").status_code,
            200,
        )
        self.assertEqual(
            client.post("/api/results/publish/", {"examination": exam_id, "division": div_a.id}, format="json").status_code,
            200,
        )

        # 8. Send Notification, Edit Notification
        notif_res = client.post(
            "/api/notifications/",
            {"title": "Exam Update", "message": "Check your results", "target_type": "division", "target_division": div_a.id},
            format="json",
        )
        self.assertEqual(notif_res.status_code, 201)
        notif_id = notif_res.data["data"]["id"]
        self.assertEqual(
            client.patch(f"/api/notifications/{notif_id}/", {"title": "Exam Update v2"}, format="json").status_code,
            200,
        )

        # 9. Verify Results & Notifications in Student Portal
        from apps.students.models import Student
        stu_user = Student.objects.get(pk=stu_id).student_profile.user
        stu_client = APIClient()
        stu_client.force_authenticate(user=stu_user)
        my_res = stu_client.get("/api/results/my-results/")
        self.assertEqual(my_res.status_code, 200)
        self.assertEqual(my_res.data["data"][0]["percentage"], 90.0)
        my_notifs = stu_client.get("/api/notifications/")
        self.assertEqual(my_notifs.status_code, 200)
        self.assertGreaterEqual(len(my_notifs.data["data"]), 2)

        # 10. Delete Mark & Delete Student
        self.assertEqual(client.delete(f"/api/marks/{mark_id}/").status_code, 200)
        self.assertEqual(client.delete(f"/api/students/{stu_id}/").status_code, 200)
