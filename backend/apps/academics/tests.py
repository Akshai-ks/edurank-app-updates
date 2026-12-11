"""Tests for Module 02: academic years, classes, divisions, subjects, and assignments."""

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.services import create_teacher_account

from .models import AcademicYear, Class, ClassSubject, Division, Subject
from .services import get_assigned_class_subjects


class AcademicStructureTests(TestCase):
    """Verify models, constraints, CRUD APIs, and division-level subject assignments."""

    def setUp(self):
        self.client = APIClient()
        self.teacher_user, _ = create_teacher_account(
            username="academics_teacher",
            password="TeacherPassword123!",
            first_name="Test",
            last_name="Teacher",
        )
        self.client.force_authenticate(user=self.teacher_user)

    def test_initial_classes_and_divisions_seeded(self):
        class_11 = Class.objects.get(name="Class 11")
        class_12 = Class.objects.get(name="Class 12")
        self.assertEqual(
            list(class_11.divisions.order_by("name").values_list("name", flat=True)),
            ["A", "B", "C", "D", "E", "F"],
        )
        self.assertEqual(
            list(class_12.divisions.order_by("name").values_list("name", flat=True)),
            ["A", "B", "C", "D", "E", "F"],
        )

    def test_academic_year_single_active_and_preservation(self):
        res1 = self.client.post(
            "/api/academic-years/",
            {
                "name": "2024-2025",
                "start_date": "2024-06-01",
                "end_date": "2025-03-31",
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(res1.status_code, 201)
        year1_id = res1.data["data"]["id"]

        # Direct creation of a second active academic year must fail
        res_dup_active = self.client.post(
            "/api/academic-years/",
            {
                "name": "2025-2026",
                "start_date": "2025-06-01",
                "end_date": "2026-03-31",
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(res_dup_active.status_code, 400)

        # Create inactive year then activate atomically
        res2 = self.client.post(
            "/api/academic-years/",
            {
                "name": "2025-2026",
                "start_date": "2025-06-01",
                "end_date": "2026-03-31",
                "is_active": False,
            },
            format="json",
        )
        self.assertEqual(res2.status_code, 201)
        year2_id = res2.data["data"]["id"]

        activate_res = self.client.post(f"/api/academic-years/{year2_id}/activate/")
        self.assertEqual(activate_res.status_code, 200)
        self.assertTrue(AcademicYear.objects.get(pk=year2_id).is_active)
        self.assertFalse(AcademicYear.objects.get(pk=year1_id).is_active)
        # Previous academic year record is preserved
        self.assertEqual(AcademicYear.objects.count(), 2)

    def test_class_and_division_crud_and_duplicate_prevention(self):
        # Duplicate class name prevented
        dup_cls = self.client.post(
            "/api/classes/",
            {"name": "class 11", "display_order": 11},
            format="json",
        )
        self.assertEqual(dup_cls.status_code, 400)

        # Create, update, disable, delete custom class
        create_cls = self.client.post(
            "/api/classes/",
            {"name": "Class 10", "display_order": 10},
            format="json",
        )
        self.assertEqual(create_cls.status_code, 201)
        cls_id = create_cls.data["data"]["id"]

        upd_cls = self.client.put(
            f"/api/classes/{cls_id}/",
            {"name": "Class 10", "display_order": 10, "is_active": False},
            format="json",
        )
        self.assertEqual(upd_cls.status_code, 200)
        self.assertFalse(upd_cls.data["data"]["is_active"])

        # Create division and prevent duplicate in same class
        div_res = self.client.post(
            "/api/divisions/",
            {"school_class": cls_id, "name": "A"},
            format="json",
        )
        self.assertEqual(div_res.status_code, 201)
        div_id = div_res.data["data"]["id"]

        dup_div = self.client.post(
            "/api/divisions/",
            {"school_class": cls_id, "name": "a"},
            format="json",
        )
        self.assertEqual(dup_div.status_code, 400)

        self.assertEqual(self.client.delete(f"/api/divisions/{div_id}/").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/classes/{cls_id}/").status_code, 200)

    def test_subject_crud_and_division_specific_assignments(self):
        year_2024 = AcademicYear.objects.create(
            name="2024-2025",
            start_date="2024-06-01",
            end_date="2025-03-31",
            is_active=True,
        )
        class_11 = Class.objects.get(name="Class 11")
        div_a = Division.objects.get(school_class=class_11, name="A")
        div_b = Division.objects.get(school_class=class_11, name="B")

        eng = self.client.post("/api/subjects/", {"name": "English", "code": "eng"}, format="json").data["data"]
        cs = self.client.post("/api/subjects/", {"name": "Computer Science", "code": "CS"}, format="json").data["data"]
        bio = self.client.post("/api/subjects/", {"name": "Biology", "code": "BIO"}, format="json").data["data"]

        # Duplicate code prevented
        dup_subj = self.client.post("/api/subjects/", {"name": "English II", "code": "ENG"}, format="json")
        self.assertEqual(dup_subj.status_code, 400)

        # Assign English + CS to Class 11 A
        assign_a = self.client.post(
            "/api/class-subjects/",
            {
                "academic_year": year_2024.id,
                "school_class": class_11.id,
                "division": div_a.id,
                "subject_ids": [eng["id"], cs["id"]],
            },
            format="json",
        )
        self.assertEqual(assign_a.status_code, 201)
        self.assertEqual(len(assign_a.data["data"]), 2)

        # Assign English + Bio to Class 11 B
        assign_b = self.client.post(
            "/api/class-subjects/",
            {
                "academic_year": year_2024.id,
                "school_class": class_11.id,
                "division": div_b.id,
                "subject_ids": [eng["id"], bio["id"]],
            },
            format="json",
        )
        self.assertEqual(assign_b.status_code, 201)

        # Duplicate assignment in Class 11 A prevented
        dup_assign = self.client.post(
            "/api/class-subjects/",
            {
                "academic_year": year_2024.id,
                "school_class": class_11.id,
                "division": div_a.id,
                "subject": cs["id"],
            },
            format="json",
        )
        self.assertEqual(dup_assign.status_code, 400)

        # Division mismatch prevented
        class_12 = Class.objects.get(name="Class 12")
        div_12_a = Division.objects.get(school_class=class_12, name="A")
        mismatch = self.client.post(
            "/api/class-subjects/",
            {
                "academic_year": year_2024.id,
                "school_class": class_11.id,
                "division": div_12_a.id,
                "subject": eng["id"],
            },
            format="json",
        )
        self.assertEqual(mismatch.status_code, 400)

        # Filter by division returns only that division's subjects
        list_a = self.client.get(f"/api/class-subjects/?school_class={class_11.id}&division={div_a.id}")
        self.assertEqual(list_a.status_code, 200)
        codes_a = {item["subject_code"] for item in list_a.data["data"]}
        self.assertEqual(codes_a, {"ENG", "CS"})

        # Protected subject cannot be deleted while assigned
        del_eng = self.client.delete(f"/api/subjects/{eng['id']}/")
        self.assertEqual(del_eng.status_code, 409)

        # Academic-year preservation: switching active year keeps 2024-2025 assignments intact
        year_2025 = AcademicYear.objects.create(
            name="2025-2026",
            start_date="2025-06-01",
            end_date="2026-03-31",
            is_active=False,
        )
        self.client.post(f"/api/academic-years/{year_2025.id}/activate/")
        self.assertEqual(ClassSubject.objects.filter(academic_year=year_2024).count(), 4)

    def test_sync_division_subjects_and_reusable_service(self):
        year = AcademicYear.objects.create(
            name="2025-2026",
            start_date="2025-06-01",
            end_date="2026-03-31",
            is_active=True,
        )
        class_11 = Class.objects.get(name="Class 11")
        div_a = Division.objects.get(school_class=class_11, name="A")
        div_b = Division.objects.get(school_class=class_11, name="B")

        eng = Subject.objects.create(name="English", code="ENG")
        cs = Subject.objects.create(name="Computer Science", code="CS")
        bio = Subject.objects.create(name="Biology", code="BIO")

        # Sync Class 11 A -> [English, CS]
        sync_a = self.client.post(
            "/api/class-subjects/sync/",
            {
                "academic_year": year.id,
                "school_class": class_11.id,
                "division": div_a.id,
                "subject_ids": [eng.id, cs.id],
            },
            format="json",
        )
        self.assertEqual(sync_a.status_code, 200)
        self.assertEqual(
            list(
                get_assigned_class_subjects(school_class=class_11, division=div_a)
                .values_list("subject__code", flat=True)
            ),
            ["CS", "ENG"],
        )

        # Sync Class 11 B -> [English, Biology]
        self.client.post(
            "/api/class-subjects/sync/",
            {
                "academic_year": year.id,
                "school_class": class_11.id,
                "division": div_b.id,
                "subject_ids": [eng.id, bio.id],
            },
            format="json",
        )
        self.assertEqual(
            list(
                get_assigned_class_subjects(school_class=class_11, division=div_b)
                .values_list("subject__code", flat=True)
            ),
            ["BIO", "ENG"],
        )

        # Change Class 11 A combination -> [English, Biology] (removes CS)
        self.client.post(
            "/api/class-subjects/sync/",
            {
                "academic_year": year.id,
                "school_class": class_11.id,
                "division": div_a.id,
                "subject_ids": [eng.id, bio.id],
            },
            format="json",
        )
        self.assertEqual(
            list(
                get_assigned_class_subjects(school_class=class_11, division=div_a)
                .values_list("subject__code", flat=True)
            ),
            ["BIO", "ENG"],
        )
