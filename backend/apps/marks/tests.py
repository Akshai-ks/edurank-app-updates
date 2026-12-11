"""Tests for Module 08: Manual Marks, Four Mark States, Validation, and Excel Processing."""

from decimal import Decimal
from io import BytesIO

import openpyxl
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from apps.academics.models import AcademicYear, Class, ClassSubject, Division, Subject
from apps.accounts.services import create_teacher_account
from apps.examinations.models import Examination, ExaminationType, ExamSubject
from apps.students.services import create_student_record

from .models import Mark


def _make_marks_excel(rows, headers=None, meta=None, filename="marks.xlsx"):
    wb = openpyxl.Workbook()
    ws = wb.active
    if meta:
        ws.append([meta])
    ws.append(headers or ["Register Number", "Student Name", "English", "CS Internal"])
    ws.append(["Max Marks", "—", 100, 20])
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return SimpleUploadedFile(
        filename,
        buf.read(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


class MarksManagementTests(TestCase):
    """Verify numeric, 0, AB, blank states, max marks validation, and Excel import transactions."""

    def setUp(self):
        self.client = APIClient()
        self.year = AcademicYear.objects.create(
            name="2025-2026", start_date="2025-06-01", end_date="2026-03-31", is_active=True
        )
        self.class_11 = Class.objects.get(name="Class 11")
        self.div_a = Division.objects.get(school_class=self.class_11, name="A")
        self.div_b = Division.objects.get(school_class=self.class_11, name="B")

        self.eng = Subject.objects.create(name="English", code="ENG")
        self.cs = Subject.objects.create(name="CS Internal", code="CSI")

        self.cs_eng = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.eng
        )
        self.cs_cs = ClassSubject.objects.create(
            academic_year=self.year, school_class=self.class_11, division=self.div_a, subject=self.cs
        )

        exam_type = ExaminationType.objects.get(code="FIRST_TERM")
        self.exam = Examination.objects.create(
            name="First Terminal 2025",
            academic_year=self.year,
            school_class=self.class_11,
            exam_type=exam_type,
            start_date="2025-10-01",
            end_date="2025-10-10",
        )
        self.exam.divisions.add(self.div_a)

        self.es_eng = ExamSubject.objects.create(examination=self.exam, class_subject=self.cs_eng, max_marks=100, pass_marks=35)
        self.es_cs = ExamSubject.objects.create(examination=self.exam, class_subject=self.cs_cs, max_marks=20, pass_marks=8)

        self.s1 = create_student_record(
            full_name="Student One", register_number="11001", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        self.s2 = create_student_record(
            full_name="Student Two", register_number="11002", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        self.s3 = create_student_record(
            full_name="Student Three", register_number="11003", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        self.s4 = create_student_record(
            full_name="Student Four", register_number="11004", school_class=self.class_11, division=self.div_a, academic_year=self.year
        )
        self.s_div_b = create_student_record(
            full_name="Div B Student", register_number="11B01", school_class=self.class_11, division=self.div_b, academic_year=self.year
        )

        self.teacher_user, _ = create_teacher_account(username="marks_teacher", password="TeacherPass123!")
        self.client.force_authenticate(user=self.teacher_user)

    def test_four_mark_states_manual_entry_and_update(self):
        # Enter numeric (18), zero (0), absent (AB), and blank ("") for CS Internal (max 20)
        res = self.client.post(
            "/api/marks/",
            {
                "exam_subject": self.es_cs.id,
                "entries": [
                    {"student": self.s1.id, "value": "18"},
                    {"student": self.s2.id, "value": "0"},
                    {"student": self.s3.id, "value": "AB"},
                    {"student": self.s4.id, "value": ""},
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)

        m1 = Mark.objects.get(student=self.s1, exam_subject=self.es_cs)
        m2 = Mark.objects.get(student=self.s2, exam_subject=self.es_cs)
        m3 = Mark.objects.get(student=self.s3, exam_subject=self.es_cs)
        m4 = Mark.objects.get(student=self.s4, exam_subject=self.es_cs)

        self.assertEqual((m1.status, m1.marks_obtained, m1.display_value), ("entered", Decimal("18.00"), "18"))
        self.assertEqual((m2.status, m2.marks_obtained, m2.display_value), ("entered", Decimal("0.00"), "0"))
        self.assertEqual((m3.status, m3.marks_obtained, m3.display_value), ("absent", None, "AB"))
        self.assertEqual((m4.status, m4.marks_obtained, m4.display_value), ("blank", None, ""))

        # Update via PUT /api/marks/{id}/
        upd = self.client.put(f"/api/marks/{m4.id}/", {"value": "15"}, format="json")
        self.assertEqual(upd.status_code, 200)
        m4.refresh_from_db()
        self.assertEqual((m4.status, m4.marks_obtained), ("entered", Decimal("15.00")))

    def test_validation_rejects_over_max_negative_and_wrong_division(self):
        # Exceeds max_marks (21 > 20)
        over = self.client.post(
            "/api/marks/",
            {"student": self.s1.id, "exam_subject": self.es_cs.id, "value": "21"},
            format="json",
        )
        self.assertEqual(over.status_code, 400)

        # Negative marks rejected
        neg = self.client.post(
            "/api/marks/",
            {"student": self.s1.id, "exam_subject": self.es_cs.id, "value": "-5"},
            format="json",
        )
        self.assertEqual(neg.status_code, 400)

        # Student from Division B rejected for Division A exam_subject
        wrong_div = self.client.post(
            "/api/marks/",
            {"student": self.s_div_b.id, "exam_subject": self.es_cs.id, "value": "10"},
            format="json",
        )
        self.assertEqual(wrong_div.status_code, 400)

    def test_excel_template_and_import_validation_rollback(self):
        # Template download contains exam metadata, students, and subject columns
        tpl = self.client.get(f"/api/marks/template/?examination={self.exam.id}&division={self.div_a.id}")
        self.assertEqual(tpl.status_code, 200)
        wb = openpyxl.load_workbook(BytesIO(tpl.content))
        ws = wb.active
        header_vals = [ws.cell(row=3, column=c).value for c in range(1, 5)]
        self.assertEqual(
            header_vals,
            ["Register Number", "Student Name", "CS Internal (Out of 20)", "English (Out of 100)"],
        )
        max_vals = [ws.cell(row=4, column=c).value for c in range(1, 5)]
        self.assertEqual(max_vals, ["Max Marks", "—", 20, 100])

        # Excel with invalid marks (25 > 20), unknown register number, and duplicate row
        bad_excel = _make_marks_excel([
            ["11001", "Student One", 85, 25],     # 25 exceeds max 20
            ["11001", "Student One", 80, 15],     # duplicate register number
            ["99999", "Ghost", 50, 10],           # wrong division / nonexistent
        ])
        prev = self.client.post(
            "/api/marks/import/",
            {"file": bad_excel, "examination": self.exam.id, "division": self.div_a.id, "mode": "preview"},
        )
        self.assertEqual(prev.status_code, 200)
        self.assertEqual(prev.data["data"]["invalid_count"], 3)

        # Confirm must abort and save 0 marks
        bad_excel.seek(0)
        abort_res = self.client.post(
            "/api/marks/import/",
            {"file": bad_excel, "examination": self.exam.id, "division": self.div_a.id, "mode": "confirm"},
        )
        self.assertEqual(abort_res.status_code, 400)
        self.assertEqual(Mark.objects.count(), 0)

        # Valid Excel with numeric, 0, AB, and blank
        good_excel = _make_marks_excel([
            ["11001", "Student One", 85, 19],
            ["11002", "Student Two", 0, "AB"],
            ["11003", "Student Three", None, 12],
        ])
        ok_res = self.client.post(
            "/api/marks/import/",
            {"file": good_excel, "examination": self.exam.id, "division": self.div_a.id, "mode": "confirm"},
        )
        self.assertEqual(ok_res.status_code, 201)
        self.assertEqual(ok_res.data["data"]["saved_count"], 6)

        m_s2_eng = Mark.objects.get(student=self.s2, exam_subject=self.es_eng)
        m_s2_cs = Mark.objects.get(student=self.s2, exam_subject=self.es_cs)
        m_s3_eng = Mark.objects.get(student=self.s3, exam_subject=self.es_eng)
        self.assertEqual((m_s2_eng.status, m_s2_eng.marks_obtained), ("entered", Decimal("0.00")))
        self.assertEqual((m_s2_cs.status, m_s2_cs.marks_obtained), ("absent", None))
        self.assertEqual((m_s3_eng.status, m_s3_eng.marks_obtained), ("blank", None))

        # Duplicate rejection when allow_update=false
        good_excel.seek(0)
        dup_reject = self.client.post(
            "/api/marks/import/",
            {
                "file": good_excel,
                "examination": self.exam.id,
                "division": self.div_a.id,
                "mode": "preview",
                "allow_update": "false",
            },
        )
        self.assertEqual(dup_reject.status_code, 200)
        self.assertGreater(dup_reject.data["data"]["invalid_count"], 0)

    def test_single_subject_excel_template_and_import(self):
        tpl = self.client.get(
            f"/api/marks/template/?examination={self.exam.id}&division={self.div_a.id}&exam_subject={self.es_cs.id}"
        )
        self.assertEqual(tpl.status_code, 200)
        wb = openpyxl.load_workbook(BytesIO(tpl.content))
        ws = wb.active
        self.assertEqual(ws.cell(row=3, column=3).value, "CS Internal (Out of 20)")

        # Fill marks into downloaded template and re-upload
        ws.cell(row=5, column=3, value=19)
        ws.cell(row=6, column=3, value="AB")
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        uploaded = SimpleUploadedFile(
            "single_subject.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        imp = self.client.post(
            "/api/marks/import/",
            {"file": uploaded, "examination": self.exam.id, "division": self.div_a.id, "mode": "confirm"},
        )
        self.assertEqual(imp.status_code, 201)
        self.assertEqual(Mark.objects.get(student=self.s1, exam_subject=self.es_cs).marks_obtained, Decimal("19.00"))
        self.assertEqual(Mark.objects.get(student=self.s2, exam_subject=self.es_cs).status, "absent")

    def test_class_register_and_excel_without_examination(self):
        # GET class-register using only school_class + division (no examination parameter)
        res = self.client.get(
            f"/api/marks/class-register/?school_class={self.class_11.id}&division={self.div_a.id}"
        )
        self.assertEqual(res.status_code, 200)
        subjects = res.data["data"]["subjects"]
        self.assertEqual(len(subjects), 2)
        self.assertEqual([s["subject_name"] for s in subjects], ["CS Internal", "English"])
        rows = res.data["data"]["rows"]
        reg_nos = [r["register_number"] for r in rows]
        self.assertIn("11001", reg_nos)
        self.assertIn("11002", reg_nos)
        self.assertIn("11003", reg_nos)

        # POST initial marks via class-register (numeric, 0, AB, blank)
        save_res = self.client.post(
            "/api/marks/class-register/",
            {
                "school_class": self.class_11.id,
                "division": self.div_a.id,
                "entries": [
                    {"student": self.s1.id, "exam_subject": self.es_cs.id, "raw_value": "18"},
                    {"student": self.s1.id, "exam_subject": self.es_eng.id, "raw_value": "91"},
                    {"student": self.s2.id, "exam_subject": self.es_cs.id, "raw_value": "AB"},
                    {"student": self.s2.id, "exam_subject": self.es_eng.id, "raw_value": "0"},
                ],
            },
            format="json",
        )
        self.assertEqual(save_res.status_code, 200)
        self.assertEqual(Mark.objects.get(student=self.s1, exam_subject=self.es_eng).marks_obtained, Decimal("91.00"))
        self.assertEqual(Mark.objects.get(student=self.s2, exam_subject=self.es_cs).status, "absent")
        self.assertEqual(Mark.objects.get(student=self.s2, exam_subject=self.es_eng).marks_obtained, Decimal("0.00"))

        # Overwrite without confirm_overwrite must ask for confirmation (409)
        conflict_res = self.client.post(
            "/api/marks/class-register/",
            {
                "school_class": self.class_11.id,
                "division": self.div_a.id,
                "entries": [
                    {"student": self.s1.id, "exam_subject": self.es_eng.id, "raw_value": "95"},
                ],
            },
            format="json",
        )
        self.assertEqual(conflict_res.status_code, 409)

        # Overwrite with confirm_overwrite=True succeeds
        confirm_res = self.client.post(
            "/api/marks/class-register/",
            {
                "school_class": self.class_11.id,
                "division": self.div_a.id,
                "confirm_overwrite": True,
                "entries": [
                    {"student": self.s1.id, "exam_subject": self.es_eng.id, "raw_value": "95"},
                ],
            },
            format="json",
        )
        self.assertEqual(confirm_res.status_code, 200)
        self.assertEqual(Mark.objects.get(student=self.s1, exam_subject=self.es_eng).marks_obtained, Decimal("95.00"))

        # Excel template + import without examination parameter
        tpl = self.client.get(
            f"/api/marks/template/?school_class={self.class_11.id}&division={self.div_a.id}"
        )
        self.assertEqual(tpl.status_code, 200)
        wb = openpyxl.load_workbook(BytesIO(tpl.content))
        ws = wb.active
        ws.cell(row=5, column=3, value=20)
        ws.cell(row=5, column=4, value=99)
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        uploaded = SimpleUploadedFile(
            "no_exam_marks.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        prev = self.client.post(
            "/api/marks/import/",
            {"file": uploaded, "school_class": self.class_11.id, "division": self.div_a.id, "mode": "preview"},
        )
        self.assertEqual(prev.status_code, 200)
        self.assertGreater(prev.data["data"]["overwrite_count"], 0)

        uploaded.seek(0)
        imp = self.client.post(
            "/api/marks/import/",
            {"file": uploaded, "school_class": self.class_11.id, "division": self.div_a.id, "mode": "confirm"},
        )
        self.assertEqual(imp.status_code, 201)
        mark_eng = Mark.objects.get(student=self.s1, exam_subject=self.es_eng)
        self.assertEqual(mark_eng.marks_obtained, Decimal("99.00"))

        # Edit Excel-uploaded mark via PATCH (numeric -> AB -> numeric) without creating duplicates
        edit_ab = self.client.patch(f"/api/marks/{mark_eng.id}/", {"value": "AB"}, format="json")
        self.assertEqual(edit_ab.status_code, 200)
        mark_eng.refresh_from_db()
        self.assertEqual(mark_eng.status, "absent")
        self.assertEqual(Mark.objects.filter(student=self.s1, exam_subject=self.es_eng).count(), 1)

        edit_num = self.client.patch(f"/api/marks/{mark_eng.id}/", {"value": "88"}, format="json")
        self.assertEqual(edit_num.status_code, 200)
        mark_eng.refresh_from_db()
        self.assertEqual(mark_eng.marks_obtained, Decimal("88.00"))

        # Delete only this mark record; student and other subject marks remain intact
        del_res = self.client.delete(f"/api/marks/{mark_eng.id}/")
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(Mark.objects.filter(pk=mark_eng.id).exists())
        self.assertTrue(Mark.objects.filter(student=self.s1, exam_subject=self.es_cs).exists())

    def test_division_b_class_subjects_work_without_exam_subject_setup(self):
        # Assign Biology ONLY to Class 11 B in ClassSubject (no ExamSubject created manually)
        bio = Subject.objects.create(name="Biology", code="BIO")
        ClassSubject.objects.create(
            academic_year=self.year,
            school_class=self.class_11,
            division=self.div_b,
            subject=bio,
        )

        # Manual class-register loads Biology automatically for Class 11 B
        reg_res = self.client.get(
            f"/api/marks/class-register/?school_class={self.class_11.id}&division={self.div_b.id}"
        )
        self.assertEqual(reg_res.status_code, 200)
        subjects = reg_res.data["data"]["subjects"]
        self.assertEqual([s["subject_name"] for s in subjects], ["Biology"])
        bio_es_id = subjects[0]["exam_subject_id"]

        # Excel template includes Biology (Out of 100) automatically
        tpl = self.client.get(
            f"/api/marks/template/?school_class={self.class_11.id}&division={self.div_b.id}"
        )
        self.assertEqual(tpl.status_code, 200)
        wb = openpyxl.load_workbook(BytesIO(tpl.content))
        ws = wb.active
        self.assertEqual(
            [ws.cell(row=3, column=c).value for c in range(1, 4)],
            ["Register Number", "Student Name", "Biology (Out of 100)"],
        )

        # Fill Biology mark in Excel and upload without any manual ExamSubject setup
        ws.cell(row=5, column=3, value=84)
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        uploaded = SimpleUploadedFile(
            "div_b_bio.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        imp = self.client.post(
            "/api/marks/import/",
            {"file": uploaded, "school_class": self.class_11.id, "division": self.div_b.id, "mode": "confirm"},
        )
        self.assertEqual(imp.status_code, 201)
        saved_mark = Mark.objects.get(student=self.s_div_b, exam_subject_id=bio_es_id)
        self.assertEqual(saved_mark.marks_obtained, Decimal("84.00"))

    def test_manage_subjects_inside_mark_entry_class_11b_workflow(self):
        phy = Subject.objects.create(name="Physics", code="PHY")
        chem = Subject.objects.create(name="Chemistry", code="CHEM")

        # 1. Initially Class 11 B has 0 configured subjects
        init_res = self.client.get(
            f"/api/marks/division-subjects/?school_class={self.class_11.id}&division={self.div_b.id}"
        )
        self.assertEqual(init_res.status_code, 200)
        self.assertEqual(len(init_res.data["data"]["configured_subjects"]), 0)

        # 2. Add Physics (Out of 50) & Chemistry (Out of 100) directly inside Mark Entry
        add_phy = self.client.post(
            "/api/marks/division-subjects/",
            {"school_class": self.class_11.id, "division": self.div_b.id, "subject": phy.id, "max_marks": "50"},
            format="json",
        )
        self.assertEqual(add_phy.status_code, 201)
        phy_es_id = add_phy.data["data"]["exam_subject_id"]

        add_chem = self.client.post(
            "/api/marks/division-subjects/",
            {"school_class": self.class_11.id, "division": self.div_b.id, "subject": chem.id, "max_marks": "100"},
            format="json",
        )
        self.assertEqual(add_chem.status_code, 201)
        chem_es_id = add_chem.data["data"]["exam_subject_id"]

        # Duplicate subject add rejected
        dup_phy = self.client.post(
            "/api/marks/division-subjects/",
            {"school_class": self.class_11.id, "division": self.div_b.id, "subject": phy.id, "max_marks": "50"},
            format="json",
        )
        self.assertEqual(dup_phy.status_code, 400)

        # 3. Manual Mark Entry shows Chemistry (100) and Physics (50)
        reg = self.client.get(
            f"/api/marks/class-register/?school_class={self.class_11.id}&division={self.div_b.id}"
        )
        self.assertEqual(reg.status_code, 200)
        self.assertEqual(
            [(s["subject_name"], s["max_marks"]) for s in reg.data["data"]["subjects"]],
            [("Chemistry", "100.00"), ("Physics", "50.00")],
        )

        # 4. Excel template includes both subject columns with max marks
        tpl = self.client.get(
            f"/api/marks/template/?school_class={self.class_11.id}&division={self.div_b.id}"
        )
        self.assertEqual(tpl.status_code, 200)
        wb = openpyxl.load_workbook(BytesIO(tpl.content))
        ws = wb.active
        self.assertEqual(
            [ws.cell(row=3, column=c).value for c in range(1, 5)],
            ["Register Number", "Student Name", "Chemistry (Out of 100)", "Physics (Out of 50)"],
        )

        # 5. Save marks manually via class-register
        man_save = self.client.post(
            "/api/marks/class-register/",
            {
                "school_class": self.class_11.id,
                "division": self.div_b.id,
                "entries": [
                    {"student": self.s_div_b.id, "exam_subject": chem_es_id, "raw_value": "92"},
                    {"student": self.s_div_b.id, "exam_subject": phy_es_id, "raw_value": "44"},
                ],
            },
            format="json",
        )
        self.assertEqual(man_save.status_code, 200)
        m_phy = Mark.objects.get(student=self.s_div_b, exam_subject_id=phy_es_id)
        self.assertEqual(m_phy.marks_obtained, Decimal("44.00"))

        # 6. Upload Excel mark update (Chemistry -> 95, Physics -> AB)
        ws.cell(row=5, column=3, value=95)
        ws.cell(row=5, column=4, value="AB")
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        uploaded = SimpleUploadedFile(
            "11b_marks.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        imp = self.client.post(
            "/api/marks/import/",
            {"file": uploaded, "school_class": self.class_11.id, "division": self.div_b.id, "mode": "confirm"},
        )
        self.assertEqual(imp.status_code, 201)
        m_chem = Mark.objects.get(student=self.s_div_b, exam_subject_id=chem_es_id)
        m_phy.refresh_from_db()
        self.assertEqual(m_chem.marks_obtained, Decimal("95.00"))
        self.assertEqual(m_phy.status, "absent")

        # 7. Edit Physics max_marks to 60 and edit individual mark to 55
        upd_subj = self.client.patch(
            f"/api/marks/division-subjects/{phy_es_id}/",
            {"max_marks": "60"},
            format="json",
        )
        self.assertEqual(upd_subj.status_code, 200)
        upd_mark = self.client.patch(f"/api/marks/{m_phy.id}/", {"value": "55"}, format="json")
        self.assertEqual(upd_mark.status_code, 200)
        m_phy.refresh_from_db()
        self.assertEqual(m_phy.marks_obtained, Decimal("55.00"))

        # 8. Deleting subject with saved marks warns (409) unless confirmed
        warn_del = self.client.delete(f"/api/marks/division-subjects/{phy_es_id}/")
        self.assertEqual(warn_del.status_code, 409)
        self.assertTrue(Mark.objects.filter(pk=m_phy.id).exists())

        # 9. Delete individual mark cleanly
        del_mark = self.client.delete(f"/api/marks/{m_phy.id}/")
        self.assertEqual(del_mark.status_code, 200)
        self.assertFalse(Mark.objects.filter(pk=m_phy.id).exists())
        self.assertTrue(Mark.objects.filter(pk=m_chem.id).exists())

    def test_zero_preconfig_dynamic_excel_and_manual_marks_with_results(self):
        # Class 11 B has ZERO pre-configured subjects
        # 1. Template download still succeeds even with 0 subjects
        tpl = self.client.get(
            f"/api/marks/template/?school_class={self.class_11.id}&division={self.div_b.id}"
        )
        self.assertEqual(tpl.status_code, 200)

        # 2. Upload Excel with brand-new subjects and custom max marks (50, 100, 200)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append([
            "Register Number",
            "Student Name",
            "Physics (Out of 50)",
            "English (Out of 100)",
            "Mathematics (Out of 200)",
        ])
        ws.append(["11B01", "Div B Student", 45, "AB", 175])
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        uploaded = SimpleUploadedFile(
            "dynamic_marks.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

        # Preview detects all 3 subjects without any prior configuration
        prev = self.client.post(
            "/api/marks/import/",
            {"file": uploaded, "school_class": self.class_11.id, "division": self.div_b.id, "mode": "preview"},
        )
        self.assertEqual(prev.status_code, 200)
        self.assertEqual(
            [(s["name"], s["max_marks"]) for s in prev.data["data"]["detected_subjects"]],
            [("Physics", "50"), ("English", "100"), ("Mathematics", "200")],
        )

        # Confirm saves subjects and marks into DB
        uploaded.seek(0)
        imp = self.client.post(
            "/api/marks/import/",
            {"file": uploaded, "school_class": self.class_11.id, "division": self.div_b.id, "mode": "confirm"},
        )
        self.assertEqual(imp.status_code, 201)

        # 3. Manual entry with a brand-new subject (Chemistry, max 150)
        man = self.client.post(
            "/api/marks/manual-entry/",
            {
                "school_class": self.class_11.id,
                "division": self.div_b.id,
                "student": self.s_div_b.id,
                "subject_name": "Chemistry",
                "max_marks": "150",
                "raw_value": "132",
            },
            format="json",
        )
        self.assertEqual(man.status_code, 201)

        # 4. Reload class-register and verify all 4 subjects & marks (including AB)
        reg = self.client.get(
            f"/api/marks/class-register/?school_class={self.class_11.id}&division={self.div_b.id}"
        )
        self.assertEqual(reg.status_code, 200)
        subj_names = {s["subject_name"]: s for s in reg.data["data"]["subjects"]}
        self.assertEqual(set(subj_names.keys()), {"Chemistry", "English", "Mathematics", "Physics"})
        row = reg.data["data"]["rows"][0]
        self.assertEqual(row["marks"][str(subj_names["Physics"]["exam_subject_id"])]["display_value"], "45")
        self.assertEqual(row["marks"][str(subj_names["English"]["exam_subject_id"])]["display_value"], "AB")
        self.assertEqual(row["marks"][str(subj_names["Mathematics"]["exam_subject_id"])]["display_value"], "175")
        self.assertEqual(row["marks"][str(subj_names["Chemistry"]["exam_subject_id"])]["display_value"], "132")

        # 5. Verify compatibility with existing result calculation
        from apps.results.services import calculate_student_exam_result
        self.exam.divisions.add(self.div_b)
        stu_res = calculate_student_exam_result(student=self.s_div_b, examination=self.exam)
        self.assertEqual(stu_res["total_marks_obtained"], Decimal("352.00"))
        self.assertEqual(stu_res["total_max_marks"], Decimal("500.00"))

    def test_explicit_publish_workflow_from_marks_to_student_portal(self):
        from apps.results.models import ResultPublication

        # 1. Upload Excel for Class 11 B with Physics (Out of 50) = 45 and English (Out of 100) = AB
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Register Number", "Student Name", "Physics (Out of 50)", "English (Out of 100)"])
        ws.append(["11B01", "Div B Student", 45, "AB"])
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        uploaded = SimpleUploadedFile(
            "pub_flow.xlsx",
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        imp = self.client.post(
            "/api/marks/import/",
            {"file": uploaded, "school_class": self.class_11.id, "division": self.div_b.id, "mode": "confirm"},
        )
        self.assertEqual(imp.status_code, 201)

        # Status is Draft before teacher clicks Publish Result
        reg = self.client.get(
            f"/api/marks/class-register/?school_class={self.class_11.id}&division={self.div_b.id}"
        )
        self.assertEqual(reg.data["data"]["examination"]["publication_status"], "draft")
        self.assertFalse(reg.data["data"]["examination"]["needs_republication"])

        # Student cannot see unpublished result yet
        self.client.force_authenticate(user=self.s_div_b.student_profile.user)
        pre_res = self.client.get("/api/results/my-results/")
        self.assertEqual(len(pre_res.data["data"]), 0)

        # Student cannot publish results (403 Forbidden)
        stu_pub = self.client.post(
            "/api/results/publish/",
            {"examination": self.exam.id, "division": self.div_b.id},
            format="json",
        )
        self.assertEqual(stu_pub.status_code, 403)

        # 2. Teacher clicks Publish Result
        self.client.force_authenticate(user=self.teacher_user)
        pub_res = self.client.post(
            "/api/results/publish/",
            {"examination": self.exam.id, "division": self.div_b.id},
            format="json",
        )
        self.assertEqual(pub_res.status_code, 200)
        self.assertEqual(pub_res.data["message"], "Results published successfully.")
        self.assertEqual(
            ResultPublication.objects.filter(examination=self.exam, division=self.div_b, status="published").count(),
            1,
        )

        # 3. Student 11B01 immediately views published result in Student Portal (with 'Absent' for AB)
        self.client.force_authenticate(user=self.s_div_b.student_profile.user)
        stu_res = self.client.get("/api/results/my-results/")
        self.assertEqual(stu_res.status_code, 200)
        self.assertEqual(len(stu_res.data["data"]), 1)
        res_item = stu_res.data["data"][0]
        self.assertEqual(res_item["total_marks_obtained"], 45.0)
        self.assertEqual(res_item["total_max_marks"], 150.0)
        eng_subj = next(s for s in res_item["subjects"] if s["subject_name"] == "English")
        self.assertEqual(eng_subj["display_marks"], "Absent")

        # 4. Teacher updates Physics mark (45 -> 48) -> status flags Updated (needs_republication=True)
        self.client.force_authenticate(user=self.teacher_user)
        m_phy = Mark.objects.get(student=self.s_div_b, exam_subject__class_subject__subject__name="Physics")
        upd = self.client.patch(f"/api/marks/{m_phy.id}/", {"value": "48"}, format="json")
        self.assertEqual(upd.status_code, 200)

        reg_upd = self.client.get(
            f"/api/marks/class-register/?school_class={self.class_11.id}&division={self.div_b.id}"
        )
        self.assertTrue(reg_upd.data["data"]["examination"]["needs_republication"])

        # 5. Teacher clicks Republish Result -> updates without duplicate ResultPublication
        repub = self.client.post(
            "/api/results/publish/",
            {"examination": self.exam.id, "division": self.div_b.id},
            format="json",
        )
        self.assertEqual(repub.status_code, 200)
        self.assertEqual(repub.data["message"], "Results republished successfully.")
        self.assertEqual(ResultPublication.objects.filter(examination=self.exam, division=self.div_b).count(), 1)

        self.client.force_authenticate(user=self.s_div_b.student_profile.user)
        stu_res_after = self.client.get("/api/results/my-results/")
        self.assertEqual(stu_res_after.data["data"][0]["total_marks_obtained"], 48.0)
