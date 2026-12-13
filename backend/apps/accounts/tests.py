"""Tests for Module 03: Teacher and Student authentication, permissions, and password flows."""

from django.contrib.auth.tokens import default_token_generator
from django.test import TestCase, override_settings
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from apps.academics.models import Class, Division
from apps.accounts.models import StudentProfile
from apps.accounts.services import create_student_account, create_teacher_account


class AuthenticationAndPermissionsTests(TestCase):
    """Verify login, role restrictions, password change/reset, and logout."""

    def setUp(self):
        self.client = APIClient()
        self.class_11 = Class.objects.get(name="Class 11")
        self.div_a = Division.objects.get(school_class=self.class_11, name="A")
        self.div_b = Division.objects.get(school_class=self.class_11, name="B")

        self.teacher_user, self.teacher_profile = create_teacher_account(
            username="teacher_alice",
            password="TeacherPass123!",
            first_name="Alice",
            last_name="Smith",
            email="alice@school.edu",
            department="Science",
        )
        self.student_user, self.student_profile, self.student_temp_pw = create_student_account(
            register_number="11001",
            school_class=self.class_11,
            division=self.div_a,
            first_name="Bob",
            last_name="Jones",
            email="bob@student.edu",
        )

    def test_teacher_login_and_logout_invalidates_token(self):
        # Wrong password rejected
        bad = self.client.post(
            "/api/auth/teacher/login/",
            {"username": "teacher_alice", "password": "WrongPassword!"},
            format="json",
        )
        self.assertEqual(bad.status_code, 401)

        # Student cannot use teacher login
        student_try = self.client.post(
            "/api/auth/teacher/login/",
            {"username": "11001", "password": self.student_temp_pw},
            format="json",
        )
        self.assertEqual(student_try.status_code, 401)

        # Valid teacher login
        ok = self.client.post(
            "/api/auth/teacher/login/",
            {"username": "teacher_alice", "password": "TeacherPass123!"},
            format="json",
        )
        self.assertEqual(ok.status_code, 200)
        token = ok.data["data"]["token"]
        self.assertEqual(ok.data["data"]["role"], "teacher")

        # Profile accessible with token
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        prof = self.client.get("/api/auth/profile/")
        self.assertEqual(prof.status_code, 200)
        self.assertEqual(prof.data["data"]["username"], "teacher_alice")

        # Logout invalidates token
        logout_res = self.client.post("/api/auth/logout/")
        self.assertEqual(logout_res.status_code, 200)
        after_logout = self.client.get("/api/auth/profile/")
        self.assertEqual(after_logout.status_code, 401)

    def test_student_login_validates_class_and_division(self):
        # Wrong division rejected even with valid register_number and password
        wrong_div = self.client.post(
            "/api/auth/student/login/",
            {
                "class_id": self.class_11.id,
                "division_id": self.div_b.id,
                "register_number": "11001",
                "password": self.student_temp_pw,
            },
            format="json",
        )
        self.assertEqual(wrong_div.status_code, 401)

        # Valid student login requires password change on first login
        ok = self.client.post(
            "/api/auth/student/login/",
            {
                "class_id": self.class_11.id,
                "division_id": self.div_a.id,
                "register_number": "11001",
                "password": self.student_temp_pw,
            },
            format="json",
        )
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.data["data"]["must_change_password"])
        self.assertEqual(ok.data["data"]["role"], "student")

    def test_role_restrictions_and_unauthorized_access(self):
        # Unauthenticated requests rejected
        self.assertEqual(self.client.get("/api/classes/").status_code, 401)
        self.assertEqual(self.client.get("/api/auth/profile/").status_code, 401)

        # Login as student
        login_res = self.client.post(
            "/api/auth/student/login/",
            {
                "class_id": self.class_11.id,
                "division_id": self.div_a.id,
                "register_number": "11001",
                "password": self.student_temp_pw,
            },
            format="json",
        )
        student_token = login_res.data["data"]["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {student_token}")

        # Student cannot access teacher academic management endpoints
        self.assertEqual(self.client.get("/api/classes/").status_code, 403)
        self.assertEqual(
            self.client.post("/api/subjects/", {"name": "Art", "code": "ART"}, format="json").status_code,
            403,
        )
        # Student cannot reset another student's password
        self.assertEqual(
            self.client.post(
                "/api/auth/reset-password/",
                {"register_number": "11001"},
                format="json",
            ).status_code,
            403,
        )

        # Student can view only their own profile
        prof = self.client.get("/api/auth/profile/")
        self.assertEqual(prof.status_code, 200)
        self.assertEqual(prof.data["data"]["register_number"], "11001")

    def test_first_login_password_change_and_teacher_reset(self):
        login_res = self.client.post(
            "/api/auth/student/login/",
            {
                "class_id": self.class_11.id,
                "division_id": self.div_a.id,
                "register_number": "11001",
                "password": self.student_temp_pw,
            },
            format="json",
        )
        old_token = login_res.data["data"]["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {old_token}")

        change_res = self.client.post(
            "/api/auth/change-password/",
            {
                "current_password": self.student_temp_pw,
                "new_password": "StudentNewPass99!",
                "confirm_password": "StudentNewPass99!",
            },
            format="json",
        )
        self.assertEqual(change_res.status_code, 200)
        self.assertFalse(change_res.data["data"]["must_change_password"])
        new_token = change_res.data["data"]["token"]
        self.assertNotEqual(old_token, new_token)

        # Old token no longer works
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {old_token}")
        self.assertEqual(self.client.get("/api/auth/profile/").status_code, 401)

        # Teacher resets student password
        self.client.credentials()
        teacher_login = self.client.post(
            "/api/auth/teacher/login/",
            {"username": "teacher_alice", "password": "TeacherPass123!"},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {teacher_login.data['data']['token']}")
        reset_res = self.client.post(
            "/api/auth/reset-password/",
            {"register_number": "11001"},
            format="json",
        )
        self.assertEqual(reset_res.status_code, 200)
        reset_temp_pw = reset_res.data["data"]["temporary_password"]
        self.assertTrue(reset_res.data["data"]["must_change_password"])

        # Student can log in with the new temporary password
        self.client.credentials()
        relogin = self.client.post(
            "/api/auth/student/login/",
            {
                "class_id": self.class_11.id,
                "division_id": self.div_a.id,
                "register_number": "11001",
                "password": reset_temp_pw,
            },
            format="json",
        )
        self.assertEqual(relogin.status_code, 200)
        self.assertTrue(relogin.data["data"]["must_change_password"])

    def test_teacher_self_service_password_reset_confirm(self):
        req_res = self.client.post(
            "/api/auth/reset-password/",
            {"email": "alice@school.edu"},
            format="json",
        )
        self.assertEqual(req_res.status_code, 200)

        uid = urlsafe_base64_encode(force_bytes(self.teacher_user.pk))
        token = default_token_generator.make_token(self.teacher_user)
        confirm_res = self.client.post(
            "/api/auth/reset-password/confirm/",
            {
                "uid": uid,
                "token": token,
                "new_password": "AliceUpdatedPass123!",
                "confirm_password": "AliceUpdatedPass123!",
            },
            format="json",
        )
        self.assertEqual(confirm_res.status_code, 200)

        login_ok = self.client.post(
            "/api/auth/teacher/login/",
            {"username": "teacher_alice", "password": "AliceUpdatedPass123!"},
            format="json",
        )
        self.assertEqual(login_ok.status_code, 200)

    def test_automatic_student_credentials_and_duplicate_rejection(self):
        from django.contrib.auth import get_user_model
        from apps.academics.models import AcademicYear

        User = get_user_model()
        year = AcademicYear.objects.create(
            name="2025-2026", start_date="2025-06-01", end_date="2026-03-31", is_active=True
        )

        # 1. Teacher creates student Akhil (1025) without entering username or password
        self.client.force_authenticate(user=self.teacher_user)
        create_res = self.client.post(
            "/api/students/",
            {
                "full_name": "Akhil",
                "register_number": "1025",
                "school_class": self.class_11.id,
                "division": self.div_a.id,
                "academic_year": year.id,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, 201)

        # 2. Password is stored hashed (never plaintext) and matches 1025@1025
        stu_user = StudentProfile.objects.get(
            school_class=self.class_11, division=self.div_a, register_number="1025"
        ).user
        self.assertNotEqual(stu_user.password, "1025@1025")
        self.assertTrue(stu_user.check_password("1025@1025"))

        # 3. Duplicate register number is rejected
        dup_res = self.client.post(
            "/api/students/",
            {
                "full_name": "Akhil Duplicate",
                "register_number": "1025",
                "school_class": self.class_11.id,
                "division": self.div_a.id,
                "academic_year": year.id,
            },
            format="json",
        )
        self.assertEqual(dup_res.status_code, 400)
        self.assertEqual(
            StudentProfile.objects.filter(
                school_class=self.class_11, division=self.div_a, register_number="1025"
            ).count(),
            1,
        )

        # 4. Student logs in using 1025 / 1025@1025
        self.client.force_authenticate(user=None)
        stu_login = self.client.post(
            "/api/auth/student/login/",
            {
                "class_id": self.class_11.id,
                "division_id": self.div_a.id,
                "register_number": "1025",
                "password": "1025@1025",
            },
            format="json",
        )
        self.assertEqual(stu_login.status_code, 200)
        self.assertEqual(stu_login.data["data"]["role"], "student")
        token = stu_login.data["data"]["token"]

        # 5. Student can access own portal (/api/auth/profile/) but NOT teacher API (/api/students/)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        prof = self.client.get("/api/auth/profile/")
        self.assertEqual(prof.status_code, 200)
        self.assertEqual(prof.data["data"]["register_number"], "1025")
        teacher_only = self.client.get("/api/students/")
        self.assertEqual(teacher_only.status_code, 403)

    def test_daily_calendar_reveal_per_student_once_per_day(self):
        from apps.academics.models import AcademicYear
        from apps.students.services import create_student_record

        year = AcademicYear.objects.create(
            name="2025-2026", start_date="2025-06-01", end_date="2026-03-31", is_active=True
        )
        s1 = create_student_record(
            full_name="Cal One", register_number="2001", school_class=self.class_11, division=self.div_a, academic_year=year
        )
        s2 = create_student_record(
            full_name="Cal Two", register_number="2002", school_class=self.class_11, division=self.div_a, academic_year=year
        )

        # Student 1 first load -> should_play is True
        self.client.force_authenticate(user=s1.student_profile.user)
        d1 = self.client.get("/api/student/dashboard/")
        self.assertEqual(d1.status_code, 200)
        self.assertTrue(d1.data["data"]["daily_calendar_reveal"]["should_play"])

        # Mark revealed
        mark_res = self.client.post("/api/auth/student/calendar-reveal/")
        self.assertEqual(mark_res.status_code, 200)

        # Refresh / re-login same day -> should_play is False
        d1_again = self.client.get("/api/student/dashboard/")
        self.assertFalse(d1_again.data["data"]["daily_calendar_reveal"]["should_play"])

        # Different student still gets should_play == True
        self.client.force_authenticate(user=s2.student_profile.user)
        d2 = self.client.get("/api/student/dashboard/")
        self.assertTrue(d2.data["data"]["daily_calendar_reveal"]["should_play"])

        # Teacher cannot call student calendar-reveal endpoint
        self.client.force_authenticate(user=self.teacher_user)
        t_res = self.client.post("/api/auth/student/calendar-reveal/")
        self.assertEqual(t_res.status_code, 403)


class PersistentStudentJWTAuthTests(TestCase):
    """Verify JWT persistent login, refresh rotation, blacklisting, /api/students/me/, and isolation."""

    def setUp(self):
        self.client = APIClient()
        self.class_11 = Class.objects.get(name="Class 11")
        self.div_a = Division.objects.get(school_class=self.class_11, name="A")
        self.teacher_user, _ = create_teacher_account(
            username="jwt_teacher",
            password="TeacherPass123!",
            first_name="JWT",
            last_name="Teacher",
            email="jwtteacher@school.edu",
        )
        self.student_a_user, self.student_a_profile, self.student_a_pw = create_student_account(
            register_number="30001",
            school_class=self.class_11,
            division=self.div_a,
            first_name="Student",
            last_name="Alpha",
            email="alpha@student.edu",
        )
        self.student_b_user, self.student_b_profile, self.student_b_pw = create_student_account(
            register_number="30002",
            school_class=self.class_11,
            division=self.div_a,
            first_name="Student",
            last_name="Beta",
            email="beta@student.edu",
        )

    def _login_student(self, register_number, password):
        return self.client.post(
            "/api/auth/student/login/",
            {
                "class_id": self.class_11.id,
                "division_id": self.div_a.id,
                "register_number": register_number,
                "password": password,
            },
            format="json",
        )

    def test_jwt_login_me_refresh_rotation_and_logout_blacklist(self):
        # 1. First-time student login returns access + refresh tokens
        login_res = self._login_student("30001", self.student_a_pw)
        self.assertEqual(login_res.status_code, 200)
        data = login_res.data["data"]
        self.assertIn("access", data)
        self.assertIn("refresh", data)
        access_1 = data["access"]
        refresh_1 = data["refresh"]

        # 2. /api/students/me/ returns authenticated student's own profile via Bearer token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_1}")
        me_res = self.client.get("/api/students/me/")
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.data["data"]["register_number"], "30001")

        # 3. Refresh endpoint rotates refresh token and blacklists the old refresh token
        self.client.credentials()
        refresh_res = self.client.post(
            "/api/auth/token/refresh/",
            {"refresh": refresh_1},
            format="json",
        )
        self.assertEqual(refresh_res.status_code, 200)
        access_2 = refresh_res.data["data"]["access"]
        refresh_2 = refresh_res.data["data"]["refresh"]
        self.assertNotEqual(refresh_1, refresh_2)

        # Old refresh token is blacklisted and rejected
        reused_res = self.client.post(
            "/api/auth/token/refresh/",
            {"refresh": refresh_1},
            format="json",
        )
        self.assertEqual(reused_res.status_code, 401)

        # New access token works on /api/students/me/
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_2}")
        me_res_2 = self.client.get("/api/students/me/")
        self.assertEqual(me_res_2.status_code, 200)
        self.assertEqual(me_res_2.data["data"]["register_number"], "30001")

        # 4. Explicit logout blacklists current refresh token
        logout_res = self.client.post(
            "/api/auth/logout/",
            {"refresh": refresh_2},
            format="json",
        )
        self.assertEqual(logout_res.status_code, 200)

        self.client.credentials()
        after_logout_refresh = self.client.post(
            "/api/auth/token/refresh/",
            {"refresh": refresh_2},
            format="json",
        )
        self.assertEqual(after_logout_refresh.status_code, 401)

        # 5. Login with another student account after logout returns that student's identity
        login_b = self._login_student("30002", self.student_b_pw)
        self.assertEqual(login_b.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_b.data['data']['access']}")
        me_b = self.client.get("/api/students/me/")
        self.assertEqual(me_b.status_code, 200)
        self.assertEqual(me_b.data["data"]["register_number"], "30002")

    def test_student_cannot_access_other_student_or_teacher_endpoints(self):
        login_a = self._login_student("30001", self.student_a_pw)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_a.data['data']['access']}")

        # Student cannot list all students or access teacher endpoints
        self.assertEqual(self.client.get("/api/students/").status_code, 403)
        self.assertEqual(self.client.get("/api/teacher/dashboard/").status_code, 403)

        # Teacher cannot access /api/students/me/
        self.client.force_authenticate(user=self.teacher_user)
        self.assertEqual(self.client.get("/api/students/me/").status_code, 403)

        # Unauthenticated cannot access /api/students/me/
        self.client.force_authenticate(user=None)
        self.client.credentials()
        self.assertEqual(self.client.get("/api/students/me/").status_code, 401)

    def test_student_photo_upload_validation_isolation_and_persistence(self):
        import tempfile
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        from apps.academics.models import AcademicYear
        from apps.students.services import create_student_record

        with tempfile.TemporaryDirectory() as tmp_media, override_settings(
            MEDIA_ROOT=tmp_media,
            MEDIA_URL="/media/",
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
        ):
            return self._run_photo_upload_test(
                BytesIO, SimpleUploadedFile, Image, AcademicYear, create_student_record
            )

    def _run_photo_upload_test(
        self, BytesIO, SimpleUploadedFile, Image, AcademicYear, create_student_record
    ):

        year = AcademicYear.objects.create(
            name="2026-2027", start_date="2026-06-01", end_date="2027-03-31", is_active=True
        )
        s1 = create_student_record(
            full_name="Photo Student One",
            register_number="40001",
            school_class=self.class_11,
            division=self.div_a,
            academic_year=year,
        )
        s2 = create_student_record(
            full_name="Photo Student Two",
            register_number="40002",
            school_class=self.class_11,
            division=self.div_a,
            academic_year=year,
        )

        # Unauthenticated rejected
        self.client.credentials()
        self.assertEqual(self.client.post("/api/students/me/photo/").status_code, 401)

        # Teacher rejected
        self.client.force_authenticate(user=self.teacher_user)
        self.assertEqual(self.client.post("/api/students/me/photo/").status_code, 403)

        # Student 1 authenticates
        self.client.force_authenticate(user=s1.student_profile.user)

        # Invalid extension / corrupted file rejected
        bad_file = SimpleUploadedFile("virus.txt", b"not an image", content_type="text/plain")
        bad_res = self.client.post("/api/students/me/photo/", {"photo": bad_file}, format="multipart")
        self.assertEqual(bad_res.status_code, 400)

        # Fake PNG rejected
        fake_png = SimpleUploadedFile("fake.png", b"not-a-real-png", content_type="image/png")
        fake_res = self.client.post("/api/students/me/photo/", {"photo": fake_png}, format="multipart")
        self.assertEqual(fake_res.status_code, 400)

        # Valid PNG upload succeeds
        buf = BytesIO()
        Image.new("RGB", (64, 64), color=(20, 36, 58)).save(buf, format="PNG")
        valid_png = SimpleUploadedFile("avatar.png", buf.getvalue(), content_type="image/png")
        ok_res = self.client.post("/api/students/me/photo/", {"photo": valid_png}, format="multipart")
        self.assertEqual(ok_res.status_code, 200)
        photo_url = ok_res.data["data"]["photo_url"]
        self.assertIn("/media/student_photos/", photo_url)

        # Returned in /api/students/me/ and /api/student/dashboard/
        me_res = self.client.get("/api/students/me/")
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.data["data"]["photo_url"], photo_url)

        dash_res = self.client.get("/api/student/dashboard/")
        self.assertEqual(dash_res.status_code, 200)
        self.assertEqual(dash_res.data["data"]["student"]["photo_url"], photo_url)

        # Student 2 still has photo_url = None (complete isolation)
        self.client.force_authenticate(user=s2.student_profile.user)
        dash_2 = self.client.get("/api/student/dashboard/")
        self.assertEqual(dash_2.status_code, 200)
        self.assertIsNone(dash_2.data["data"]["student"]["photo_url"])

        # Re-authenticate as Student 1 for replace, profile-update independence, and delete checks
        self.client.force_authenticate(user=s1.student_profile.user)
        orig_full_name = s1.full_name
        orig_register = s1.register_number
        orig_class = s1.school_class
        orig_division = s1.division

        # Replacing photo via POST updates photo_url without altering student identity fields
        buf2 = BytesIO()
        Image.new("RGB", (64, 64), color=(180, 60, 40)).save(buf2, format="JPEG")
        valid_jpg = SimpleUploadedFile("avatar2.jpg", buf2.getvalue(), content_type="image/jpeg")
        replace_res = self.client.post("/api/students/me/photo/", {"photo": valid_jpg}, format="multipart")
        self.assertEqual(replace_res.status_code, 200)
        replaced_url = replace_res.data["data"]["photo_url"]
        self.assertIn("/media/student_photos/", replaced_url)
        self.assertNotEqual(replaced_url, photo_url)
        s1.refresh_from_db()
        self.assertEqual(s1.full_name, orig_full_name)
        self.assertEqual(s1.register_number, orig_register)
        self.assertEqual(s1.school_class, orig_class)
        self.assertEqual(s1.division, orig_division)

        # Updating profile fields via PATCH /api/auth/profile/ preserves uploaded photo_url
        prof_res = self.client.patch(
            "/api/auth/profile/",
            {"first_name": "Updated", "last_name": "Student", "email": "updated_s1@example.com"},
            format="json",
        )
        self.assertEqual(prof_res.status_code, 200)
        me_after_patch = self.client.get("/api/students/me/")
        self.assertEqual(me_after_patch.status_code, 200)
        self.assertEqual(me_after_patch.data["data"]["photo_url"], replaced_url)

        # Deleting photo via DELETE /api/students/me/photo/ clears photo_url to None
        del_res = self.client.delete("/api/students/me/photo/")
        self.assertEqual(del_res.status_code, 200)
        self.assertIsNone(del_res.data["data"]["photo_url"])
        me_after_del = self.client.get("/api/students/me/")
        self.assertEqual(me_after_del.status_code, 200)
        self.assertIsNone(me_after_del.data["data"]["photo_url"])
        dash_after_del = self.client.get("/api/student/dashboard/")
        self.assertEqual(dash_after_del.status_code, 200)
        self.assertIsNone(dash_after_del.data["data"]["student"]["photo_url"])

        # Clean up uploaded test file if any remains
        s1.refresh_from_db()
        if s1.photo:
            s1.photo.delete(save=False)
