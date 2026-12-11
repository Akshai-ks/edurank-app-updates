"""Tests for Module 11 Part B: Targeted Notifications and Read/Unread Tracking."""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.academics.models import AcademicYear, Class, Division
from apps.accounts.services import create_teacher_account
from apps.students.services import create_student_record


class NotificationTests(TestCase):
    """Verify audience targeting, expiry filtering, read/unread status, and permissions."""

    def setUp(self):
        self.client = APIClient()
        self.year = AcademicYear.objects.create(
            name="2025-2026", start_date="2025-06-01", end_date="2026-03-31", is_active=True
        )
        self.class_11 = Class.objects.get(name="Class 11")
        self.class_12 = Class.objects.get(name="Class 12")
        self.div_11a = Division.objects.get(school_class=self.class_11, name="A")
        self.div_11b = Division.objects.get(school_class=self.class_11, name="B")
        self.div_12a = Division.objects.get(school_class=self.class_12, name="A")

        self.s11a = create_student_record(
            full_name="S11A", register_number="11A01", school_class=self.class_11, division=self.div_11a, academic_year=self.year
        )
        self.s11b = create_student_record(
            full_name="S11B", register_number="11B01", school_class=self.class_11, division=self.div_11b, academic_year=self.year
        )
        self.s12a = create_student_record(
            full_name="S12A", register_number="12A01", school_class=self.class_12, division=self.div_12a, academic_year=self.year
        )
        self.teacher_user, _ = create_teacher_account(username="notif_teacher", password="TeacherPass123!")

    def test_notification_targeting_read_status_and_expiry(self):
        self.client.force_authenticate(user=self.teacher_user)

        # Send to Class 11 only
        r_cls = self.client.post(
            "/api/notifications/",
            {"title": "Class 11 Notice", "message": "Assembly at 9 AM", "target_type": "class", "target_class": self.class_11.id},
            format="json",
        )
        self.assertEqual(r_cls.status_code, 201)
        notif_id = r_cls.data["data"]["id"]

        # Send expired notice to all
        self.client.post(
            "/api/notifications/",
            {
                "title": "Old Notice",
                "message": "Expired",
                "target_type": "all",
                "expires_at": (timezone.now() - timedelta(days=1)).isoformat(),
            },
            format="json",
        )

        # Class 12 student should NOT see Class 11 notice
        self.client.force_authenticate(user=self.s12a.student_profile.user)
        s12_list = self.client.get("/api/notifications/")
        self.assertEqual(len(s12_list.data["data"]), 0)

        # Class 11 A student sees 1 active unread notice (expired hidden by default)
        self.client.force_authenticate(user=self.s11a.student_profile.user)
        s11_list = self.client.get("/api/notifications/")
        self.assertEqual(len(s11_list.data["data"]), 1)
        self.assertEqual(s11_list.data["meta"]["unread_count"], 1)

        # Include expired history
        s11_hist = self.client.get("/api/notifications/?include_expired=true")
        self.assertEqual(len(s11_hist.data["data"]), 2)

        # Mark as read
        read_res = self.client.post(f"/api/notifications/{notif_id}/read/")
        self.assertEqual(read_res.status_code, 200)
        self.assertEqual(read_res.data["data"]["unread_count"], 0)

        # Student cannot create notifications
        self.assertEqual(
            self.client.post("/api/notifications/", {"title": "Hack", "message": "No", "target_type": "all"}, format="json").status_code,
            403,
        )

    def test_teacher_notifications_inbox_targeting_and_read_tracking(self):
        from apps.accounts.models import TeacherProfile
        from django.contrib.auth import get_user_model

        User = get_user_model()
        principal = User.objects.create_user(
            username="principal1", password="Password123!", is_staff=True, first_name="Principal", last_name="Admin"
        )
        t2_user = User.objects.create_user(username="teacher2", password="Password123!", first_name="Second")
        t2_profile = TeacherProfile.objects.create(user=t2_user, is_active=True)

        # Principal sends an announcement to all teachers and a specific notice to teacher2
        self.client.force_authenticate(user=principal)
        res_all = self.client.post(
            "/api/notifications/",
            {
                "title": "Marks Submission Deadline",
                "message": "Submit all Class 11 marks by Friday.",
                "target_type": "all_teachers",
                "notification_type": "marks_instruction",
            },
            format="json",
        )
        self.assertEqual(res_all.status_code, 201)
        all_notif_id = res_all.data["data"]["id"]

        res_t2 = self.client.post(
            "/api/notifications/",
            {
                "title": "Subject Assignment Update",
                "message": "You have been assigned Physics Lab.",
                "target_type": "teacher",
                "target_teacher": t2_profile.id,
                "notification_type": "assignment_change",
            },
            format="json",
        )
        self.assertEqual(res_t2.status_code, 201)

        # Teacher 1 sees only the all_teachers notice (not teacher2's personal notice)
        self.client.force_authenticate(user=self.teacher_user)
        t1_inbox = self.client.get("/api/notifications/teacher-inbox/")
        self.assertEqual(t1_inbox.status_code, 200)
        self.assertEqual(len(t1_inbox.data["data"]), 1)
        self.assertEqual(t1_inbox.data["meta"]["unread_count"], 1)
        self.assertEqual(t1_inbox.data["data"][0]["title"], "Marks Submission Deadline")

        # Teacher 2 sees both notices (2 unread)
        self.client.force_authenticate(user=t2_user)
        t2_inbox = self.client.get("/api/notifications/teacher-inbox/")
        self.assertEqual(t2_inbox.status_code, 200)
        self.assertEqual(len(t2_inbox.data["data"]), 2)
        self.assertEqual(t2_inbox.data["meta"]["unread_count"], 2)

        # Teacher 2 marks one as read -> unread_count becomes 1, history preserved
        mark_one = self.client.post(f"/api/notifications/{all_notif_id}/teacher-read/")
        self.assertEqual(mark_one.status_code, 200)
        self.assertEqual(mark_one.data["data"]["unread_count"], 1)

        # Teacher 2 marks all remaining as read -> unread_count becomes 0
        mark_all = self.client.post("/api/notifications/teacher-read-all/")
        self.assertEqual(mark_all.status_code, 200)
        self.assertEqual(mark_all.data["data"]["unread_count"], 0)

        t2_inbox_after = self.client.get("/api/notifications/teacher-inbox/")
        self.assertEqual(len(t2_inbox_after.data["data"]), 2)
        self.assertEqual(t2_inbox_after.data["meta"]["unread_count"], 0)

        # Duplicate notification prevention (rapid repeat within 15s)
        self.client.force_authenticate(user=self.teacher_user)
        dup_payload = {
            "title": "Class 11 A Notice",
            "message": "Bring lab record tomorrow.",
            "target_type": "division",
            "target_class": self.class_11.id,
            "target_division": self.div_11a.id,
        }
        first_send = self.client.post("/api/notifications/", dup_payload, format="json")
        self.assertEqual(first_send.status_code, 201)
        second_send = self.client.post("/api/notifications/", dup_payload, format="json")
        self.assertEqual(second_send.status_code, 409)

        # Filtered teacher history for Class 11 A
        hist = self.client.get(
            f"/api/notifications/?school_class={self.class_11.id}&division={self.div_11a.id}"
        )
        self.assertEqual(hist.status_code, 200)
        self.assertTrue(any(n["title"] == "Class 11 A Notice" for n in hist.data["data"]))
