"""Excel template generation, validation, and error report generation for marks."""

import re
from decimal import Decimal, InvalidOperation
from io import BytesIO

import openpyxl
from openpyxl.styles import Font, PatternFill

from apps.examinations.models import ExamSubject
from apps.students.models import Student

from .models import Mark
from .services import (
    parse_mark_input,
    resolve_division_exam_subjects,
    resolve_or_create_dynamic_exam_subject,
)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
SCHOOL_NAME = "Vivekodayam Boys Higher Secondary School"


def build_marks_template_workbook(*, examination, division, exam_subject=None):
    """
    Generate an .xlsx template containing school/exam metadata, student register numbers,
    names, applicable subjects from the configured examination, and maximum marks.
    When `exam_subject` is provided, generates a focused single-subject template.
    """
    if exam_subject is not None:
        exam_subjects = [exam_subject]
    else:
        _, exam_subjects = resolve_division_exam_subjects(
            school_class=examination.school_class,
            division=division,
            examination=examination,
        )

    students = list(
        Student.objects.filter(
            academic_year=examination.academic_year,
            school_class=examination.school_class,
            division=division,
            is_active=True,
        ).order_by("register_number")
    )

    existing_marks = {
        (m.student_id, m.exam_subject_id): m
        for m in Mark.objects.filter(
            exam_subject__in=exam_subjects,
            student__in=students,
        )
    }

    wb = openpyxl.Workbook()

    # Sheet 1: Instructions
    ws_info = wb.active
    ws_info.title = "Instructions"
    ws_info.cell(row=1, column=1, value=f"{SCHOOL_NAME} — Marks Entry Instructions").font = Font(bold=True, size=13)
    instructions = [
        ("Class / Division", f"{examination.school_class.name} — Division {division.name}"),
        ("Examination", f"{examination.name} ({examination.academic_year.name})"),
        ("1. Marks Sheet", "Enter obtained marks in the 'Marks' sheet for each student and subject column."),
        ("2. Absent Entry", "Type ABSENT (or AB) for students who were absent for a subject."),
        ("3. Register Numbers", "Do not modify Register Number or Student Name columns."),
        ("4. Maximum Marks", "Maximum marks are defined on the 'Subject Setup' sheet and row 4 of 'Marks'."),
        ("5. Blank Cells", "Leave a cell blank if the student did not appear or marks are not yet available."),
    ]
    for idx, (label, desc) in enumerate(instructions, start=3):
        c1 = ws_info.cell(row=idx, column=1, value=label)
        c1.font = Font(bold=True)
        ws_info.cell(row=idx, column=2, value=desc)
    ws_info.column_dimensions["A"].width = 24
    ws_info.column_dimensions["B"].width = 78

    # Sheet 2: Marks (kept as wb.active for backward compatibility with existing callers/tests)
    ws = wb.create_sheet(title="Marks")
    wb.active = 1

    # Metadata rows
    ws.cell(row=1, column=1, value=f"School: {SCHOOL_NAME}").font = Font(bold=True, size=12)
    ws.cell(
        row=2,
        column=1,
        value=(
            f"Academic Year: {examination.academic_year.name} | "
            f"Class: {examination.school_class.name} | "
            f"Division: {division.name} | "
            f"Examination: {examination.name}"
        ),
    )

    # Row 3: Table headers
    def _format_subject_header(es):
        max_lbl = (
            int(es.max_marks)
            if es.max_marks == es.max_marks.to_integral_value()
            else float(es.max_marks)
        )
        return f"{es.class_subject.subject.name} (Out of {max_lbl})"

    if exam_subjects:
        headers = ["Register Number", "Student Name"] + [
            _format_subject_header(es) for es in exam_subjects
        ]
    else:
        headers = [
            "Register Number",
            "Student Name",
            "English (Out of 100)",
            "Mathematics (Out of 100)",
        ]
    header_fill = PatternFill(start_color="1E40AF", end_color="1E40AF", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = 24

    # Row 4: Maximum marks row
    ws.cell(row=4, column=1, value="Max Marks").font = Font(bold=True)
    ws.cell(row=4, column=2, value="—")
    if exam_subjects:
        for idx, es in enumerate(exam_subjects, start=3):
            max_val = float(es.max_marks) if es.max_marks != es.max_marks.to_integral_value() else int(es.max_marks)
            c = ws.cell(row=4, column=idx, value=max_val)
            c.font = Font(bold=True)
    else:
        for idx in (3, 4):
            c = ws.cell(row=4, column=idx, value=100)
            c.font = Font(bold=True)

    # Row 5+: Students & current marks
    for row_idx, stu in enumerate(students, start=5):
        ws.cell(row=row_idx, column=1, value=stu.register_number)
        ws.cell(row=row_idx, column=2, value=stu.full_name)
        for col_offset, es in enumerate(exam_subjects, start=3):
            mark = existing_marks.get((stu.id, es.id))
            if mark:
                val = mark.display_value
                if mark.status == "entered" and mark.marks_obtained is not None:
                    num = mark.marks_obtained
                    val = int(num) if num == num.to_integral_value() else float(num)
                ws.cell(row=row_idx, column=col_offset, value=val if val != "" else None)

    # Sheet 3: Subject Setup
    ws_setup = wb.create_sheet(title="Subject Setup")
    setup_headers = ["Subject Name", "Subject Code", "Maximum Marks"]
    for col_idx, h in enumerate(setup_headers, start=1):
        cell = ws_setup.cell(row=1, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = header_font
        ws_setup.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = 26

    if exam_subjects:
        for r_idx, es in enumerate(exam_subjects, start=2):
            subj = es.class_subject.subject
            max_val = float(es.max_marks) if es.max_marks != es.max_marks.to_integral_value() else int(es.max_marks)
            ws_setup.cell(row=r_idx, column=1, value=subj.name)
            ws_setup.cell(row=r_idx, column=2, value=subj.code)
            ws_setup.cell(row=r_idx, column=3, value=max_val)
    else:
        for r_idx, (s_name, s_code) in enumerate([("English", "ENG"), ("Mathematics", "MAT")], start=2):
            ws_setup.cell(row=r_idx, column=1, value=s_name)
            ws_setup.cell(row=r_idx, column=2, value=s_code)
            ws_setup.cell(row=r_idx, column=3, value=100)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


_OUT_OF_RE = re.compile(r"^(.*?)\s*\(\s*out\s+of\s+(\d+(?:\.\d+)?)\s*\)\s*$", re.IGNORECASE)


def _parse_subject_header(col_title, row4_val=None):
    """
    Extract (subject_name, max_marks) dynamically from an Excel column header.
    Supports 'Physics (Out of 50)', 'Mathematics (Out of 200)', or plain 'English'.
    """
    match = _OUT_OF_RE.match(col_title)
    if match:
        subj_name = " ".join(match.group(1).strip().split())
        max_marks = Decimal(match.group(2))
        return subj_name, max_marks

    subj_name = " ".join(col_title.strip().split())
    if row4_val is not None and str(row4_val).strip() not in ("", "—", "-"):
        try:
            parsed_max = Decimal(str(row4_val).strip())
            if parsed_max.is_finite() and parsed_max > 0:
                return subj_name, parsed_max
        except (InvalidOperation, ValueError):
            pass
    return subj_name, Decimal("100")


def validate_and_parse_marks_excel(
    uploaded_file,
    *,
    examination,
    division,
    allow_update=True,
    materialize_subjects=False,
):
    """
    Validate uploaded marks Excel file against the configured Examination and Division.
    Returns {total_rows, valid_count, invalid_count, valid_entries, invalid_rows, preview_rows}.
    """
    filename = getattr(uploaded_file, "name", "")
    if not filename.lower().endswith(".xlsx"):
        raise ValueError("Only .xlsx Excel files are supported.")
    if getattr(uploaded_file, "size", 0) > MAX_UPLOAD_BYTES:
        raise ValueError("Uploaded file exceeds the 5 MB size limit.")

    try:
        wb = openpyxl.load_workbook(uploaded_file, data_only=True)
    except Exception as exc:
        raise ValueError(f"Unable to read Excel file: {exc}") from exc

    ws = wb["Marks"] if "Marks" in wb.sheetnames else wb.active
    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        raise ValueError("The uploaded Excel file is empty.")

    # Read optional 'Subject Setup' sheet for explicit maximum marks overrides
    setup_max_by_key = {}
    if "Subject Setup" in wb.sheetnames:
        setup_rows = list(wb["Subject Setup"].iter_rows(values_only=True))
        if setup_rows:
            s_hdr = [str(c or "").strip().lower() for c in setup_rows[0]]
            if "subject name" in s_hdr and "maximum marks" in s_hdr:
                sn_idx = s_hdr.index("subject name")
                sc_idx = s_hdr.index("subject code") if "subject code" in s_hdr else None
                mm_idx = s_hdr.index("maximum marks")
                for s_row in setup_rows[1:]:
                    if not s_row or len(s_row) <= mm_idx:
                        continue
                    s_name = str(s_row[sn_idx] or "").strip().lower()
                    s_code = str(s_row[sc_idx] or "").strip().lower() if (sc_idx is not None and len(s_row) > sc_idx) else ""
                    raw_mm = s_row[mm_idx]
                    if raw_mm is not None and str(raw_mm).strip() != "":
                        try:
                            mm_dec = Decimal(str(raw_mm).strip())
                            if mm_dec.is_finite() and mm_dec > 0:
                                if s_name:
                                    setup_max_by_key[s_name] = mm_dec
                                if s_code:
                                    setup_max_by_key[s_code] = mm_dec
                        except (InvalidOperation, ValueError):
                            pass

    # Locate the header row containing 'Register Number' & 'Student Name'
    header_row_idx = None
    for idx, row in enumerate(all_rows[:10]):
        normalized = [str(c or "").strip().lower() for c in row]
        if "register number" in normalized and "student name" in normalized:
            header_row_idx = idx
            break

    if header_row_idx is None:
        raise ValueError("Could not find 'Register Number' and 'Student Name' columns in the Excel file.")

    # Verify metadata row if present above header
    for meta_row in all_rows[:header_row_idx]:
        meta_text = " ".join(str(c or "") for c in meta_row)
        if "Class:" in meta_text and f"Class: {examination.school_class.name}" not in meta_text:
            raise ValueError(f"Excel metadata class does not match '{examination.school_class.name}'.")
        if "Division:" in meta_text and f"Division: {division.name}" not in meta_text:
            raise ValueError(f"Excel metadata division does not match '{division.name}'.")
        if "Examination:" in meta_text and f"Examination: {examination.name}" not in meta_text:
            raise ValueError(f"Excel metadata examination does not match '{examination.name}'.")

    header_row = all_rows[header_row_idx]
    col_map = {str(c or "").strip().lower(): i for i, c in enumerate(header_row) if c is not None}
    reg_col = col_map["register number"]
    name_col = col_map["student name"]

    _, exam_subjects = resolve_division_exam_subjects(
        school_class=examination.school_class,
        division=division,
        examination=examination,
    )
    es_by_name = {es.class_subject.subject.name.strip().lower(): es for es in exam_subjects}
    es_by_code = {es.class_subject.subject.code.strip().lower(): es for es in exam_subjects}

    # Check if the row immediately below the header is a "Max Marks" row
    max_marks_row = None
    if header_row_idx + 1 < len(all_rows):
        cand = all_rows[header_row_idx + 1]
        if cand and reg_col < len(cand) and str(cand[reg_col] or "").strip().lower() in ("max marks", "maximum marks"):
            max_marks_row = cand

    subject_columns = []
    seen_subjects = set()
    for col_idx, raw_col in enumerate(header_row):
        if col_idx in (reg_col, name_col) or raw_col is None:
            continue
        col_title = str(raw_col).strip()
        if not col_title:
            continue
        row4_val = max_marks_row[col_idx] if (max_marks_row and col_idx < len(max_marks_row)) else None
        subj_name, max_marks = _parse_subject_header(col_title, row4_val=row4_val)
        if subj_name and subj_name.lower() in setup_max_by_key:
            max_marks = setup_max_by_key[subj_name.lower()]
        if not subj_name:
            raise ValueError(f"Invalid subject column header '{col_title}'.")
        if max_marks <= 0:
            raise ValueError(f"Maximum marks for '{subj_name}' must be greater than 0.")
        if subj_name.lower() in seen_subjects:
            raise ValueError(f"Duplicate subject column '{subj_name}' in Excel file.")
        seen_subjects.add(subj_name.lower())

        matched_es = es_by_name.get(subj_name.lower()) or es_by_code.get(subj_name.lower())
        subject_columns.append(
            {
                "col_idx": col_idx,
                "col_title": col_title,
                "subject_name": subj_name,
                "max_marks": max_marks,
                "exam_subject": matched_es,
            }
        )

    if not subject_columns:
        raise ValueError("No subject columns found in the Excel file.")

    students_by_reg = {
        s.register_number.strip().lower(): s
        for s in Student.objects.filter(
            academic_year=examination.academic_year,
            school_class=examination.school_class,
            division=division,
        )
    }

    matched_es_list = [c["exam_subject"] for c in subject_columns if c["exam_subject"] is not None]
    existing_marks = {
        (m.student_id, m.exam_subject_id): m
        for m in Mark.objects.filter(
            exam_subject__in=matched_es_list,
            student__in=students_by_reg.values(),
        )
    }

    seen_reg_nos = set()
    valid_entries = []
    preview_rows = []
    invalid_rows = []

    for offset, row in enumerate(all_rows[header_row_idx + 1 :], start=header_row_idx + 2):
        if row is None or all(v is None or str(v).strip() == "" for v in row):
            continue

        reg_raw = str(row[reg_col] or "").strip() if reg_col < len(row) else ""
        if reg_raw.lower() in ("max marks", "maximum marks"):
            continue

        stu_name = str(row[name_col] or "").strip() if name_col < len(row) else ""
        row_errors = []

        if not reg_raw:
            row_errors.append("Register Number is required.")
            matched_student = None
        else:
            reg_key = reg_raw.lower()
            if reg_key in seen_reg_nos:
                row_errors.append(f"Duplicate Register Number '{reg_raw}' in uploaded file.")
            seen_reg_nos.add(reg_key)
            matched_student = students_by_reg.get(reg_key)
            if not matched_student:
                row_errors.append(
                    f"Register Number '{reg_raw}' does not belong to {examination.school_class.name} Division {division.name}."
                )

        row_subject_values = {}
        row_entries = []
        for col_info in subject_columns:
            col_idx = col_info["col_idx"]
            col_title = col_info["col_title"]
            es = col_info["exam_subject"]
            max_marks = col_info["max_marks"]
            raw_cell = row[col_idx] if col_idx < len(row) else None
            status_val, marks_val, err = parse_mark_input(raw_cell, max_marks)
            if err:
                row_errors.append(f"{col_title}: {err}")
            else:
                if (
                    not allow_update
                    and matched_student
                    and es is not None
                    and status_val != "blank"
                    and (matched_student.id, es.id) in existing_marks
                    and existing_marks[(matched_student.id, es.id)].status != "blank"
                ):
                    row_errors.append(f"{col_title}: Duplicate mark entry already exists for {reg_raw}.")
                else:
                    row_subject_values[col_title] = (
                        "AB"
                        if status_val == "absent"
                        else ("" if status_val == "blank" else str(marks_val))
                    )
                    if matched_student:
                        row_entries.append(
                            {
                                "student": matched_student,
                                "col_info": col_info,
                                "exam_subject": es,
                                "status": status_val,
                                "marks_obtained": marks_val,
                            }
                        )

        row_summary = {
            "row_number": offset,
            "register_number": reg_raw,
            "student_name": matched_student.full_name if matched_student else stu_name,
            "marks": row_subject_values,
        }

        if row_errors:
            invalid_rows.append({**row_summary, "errors": row_errors})
        else:
            preview_rows.append(row_summary)
            valid_entries.extend(row_entries)

    overwrite_count = 0
    for entry in valid_entries:
        es = entry["exam_subject"]
        if es is not None:
            prev = existing_marks.get((entry["student"].id, es.id))
            if prev and prev.status != "blank" and entry["status"] != "blank":
                overwrite_count += 1

    if materialize_subjects and not invalid_rows:
        for col_info in subject_columns:
            col_info["exam_subject"] = resolve_or_create_dynamic_exam_subject(
                school_class=examination.school_class,
                division=division,
                examination=examination,
                subject_name=col_info["subject_name"],
                max_marks=col_info["max_marks"],
            )
        for entry in valid_entries:
            entry["exam_subject"] = entry["col_info"]["exam_subject"]

    for entry in valid_entries:
        entry.pop("col_info", None)

    return {
        "total_rows": len(preview_rows) + len(invalid_rows),
        "valid_count": len(preview_rows),
        "invalid_count": len(invalid_rows),
        "overwrite_count": overwrite_count,
        "detected_subjects": [
            {"name": c["subject_name"], "max_marks": str(c["max_marks"])}
            for c in subject_columns
        ],
        "valid_entries": valid_entries,
        "preview_rows": preview_rows,
        "invalid_rows": invalid_rows,
    }


def build_marks_error_report_workbook(invalid_rows):
    """Generate an .xlsx error report for invalid mark upload rows."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Marks Import Errors"

    headers = ["Row Number", "Register Number", "Student Name", "Errors"]
    fill = PatternFill(start_color="B91C1C", end_color="B91C1C", fill_type="solid")
    font = Font(color="FFFFFF", bold=True)
    for col_idx, h in enumerate(headers, start=1):
        c = ws.cell(row=1, column=col_idx, value=h)
        c.fill = fill
        c.font = font
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = 24
    ws.column_dimensions["D"].width = 56

    for r in invalid_rows:
        ws.append(
            [
                r.get("row_number", ""),
                r.get("register_number", ""),
                r.get("student_name", ""),
                "; ".join(r.get("errors", [])),
            ]
        )

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
