"""Excel template generation, validation, and error report generation using openpyxl."""

from datetime import date, datetime
from io import BytesIO

import openpyxl
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from openpyxl.styles import Font, PatternFill

from apps.academics.models import Class, Division
from apps.accounts.models import StudentProfile

from .models import Student

User = get_user_model()

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

TEMPLATE_HEADERS = [
    "Student Name",
    "Register Number",
    "Class",
    "Division",
    "Date of Birth",
    "Phone",
    "Email",
]


def _normalize_header(val):
    return str(val or "").strip().lower()


def _parse_dob(raw):
    if raw is None or str(raw).strip() == "":
        return None, None
    if isinstance(raw, datetime):
        return raw.date(), None
    if isinstance(raw, date):
        return raw, None
    text = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date(), None
        except ValueError:
            continue
    return None, "Invalid Date of Birth format (use YYYY-MM-DD)."


def build_student_template_workbook(school_class=None, division=None, simple=False):
    """Generate a preformatted .xlsx template for student bulk import."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Students"

    header_fill = PatternFill(start_color="1E40AF", end_color="1E40AF", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    headers = ["Student Name", "Register Number"] if simple else TEMPLATE_HEADERS
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = 24

    # Instructions sheet
    info = wb.create_sheet(title="Instructions")
    info.append(["Field", "Requirement / Format"])
    info.append(["Student Name", "Required (Full name of the student)"])
    info.append(["Register Number", "Required (Unique within the selected class and division)"])
    info.append(["Class", f"Required (e.g. {school_class.name if school_class else 'Class 11'})"])
    info.append(["Division", f"Required (e.g. {division.name if division else 'A'})"])
    info.append(["Date of Birth", "Optional (YYYY-MM-DD)"])
    info.append(["Phone", "Optional"])
    info.append(["Email", "Optional (valid email address)"])
    info.column_dimensions["A"].width = 20
    info.column_dimensions["B"].width = 50

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def validate_and_parse_student_excel(
    uploaded_file,
    *,
    selected_class=None,
    selected_division=None,
):
    """Validate uploaded Excel file and return structured valid_rows and invalid_rows."""
    filename = getattr(uploaded_file, "name", "")
    if not filename.lower().endswith(".xlsx"):
        raise ValueError("Only .xlsx Excel files are supported.")
    if getattr(uploaded_file, "size", 0) > MAX_UPLOAD_BYTES:
        raise ValueError("Uploaded file exceeds the 5 MB size limit.")

    try:
        wb = openpyxl.load_workbook(uploaded_file, data_only=True)
    except Exception as exc:
        raise ValueError(f"Unable to read Excel file: {exc}") from exc

    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        raw_headers = next(rows_iter)
    except StopIteration as exc:
        raise ValueError("The uploaded Excel file is empty.") from exc

    header_map = {_normalize_header(h): idx for idx, h in enumerate(raw_headers) if h is not None}
    required_headers = (
        ["student name", "register number"]
        if (selected_class and selected_division)
        else ["student name", "register number", "class", "division"]
    )
    missing_headers = [h for h in required_headers if h not in header_map]
    if missing_headers:
        raise ValueError(
            f"Missing required column(s): {', '.join(h.title() for h in missing_headers)}."
        )

    existing_scoped_keys = {
        (cls_id, div_id, reg.strip().lower())
        for cls_id, div_id, reg in Student.objects.values_list(
            "school_class_id", "division_id", "register_number"
        )
    } | {
        (cls_id, div_id, reg.strip().lower())
        for cls_id, div_id, reg in StudentProfile.objects.values_list(
            "school_class_id", "division_id", "register_number"
        )
    }

    classes_by_name = {c.name.strip().lower(): c for c in Class.objects.all()}
    divisions_by_key = {
        (d.school_class_id, d.name.strip().lower()): d
        for d in Division.objects.select_related("school_class").all()
    }

    seen_scoped_keys = set()
    valid_rows = []
    invalid_rows = []

    def _cell(row, key):
        idx = header_map.get(key)
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    for row_num, row in enumerate(rows_iter, start=2):
        if row is None or all(v is None or str(v).strip() == "" for v in row):
            continue

        student_name = str(_cell(row, "student name") or "").strip()
        reg_no = str(_cell(row, "register number") or "").strip()
        class_name = str(
            _cell(row, "class") or (selected_class.name if selected_class else "")
        ).strip()
        div_name = str(
            _cell(row, "division") or (selected_division.name if selected_division else "")
        ).strip()
        raw_dob = _cell(row, "date of birth")
        phone = str(_cell(row, "phone") or "").strip()
        email = str(_cell(row, "email") or "").strip()

        row_errors = []

        if not student_name:
            row_errors.append("Student Name is required.")

        matched_class = None
        if not class_name:
            row_errors.append("Class is required.")
        else:
            matched_class = classes_by_name.get(class_name.lower())
            if not matched_class:
                row_errors.append(f"Class '{class_name}' does not exist.")
            elif selected_class and matched_class.id != selected_class.id:
                row_errors.append(f"Class '{class_name}' does not match selected '{selected_class.name}'.")

        matched_division = None
        if not div_name:
            row_errors.append("Division is required.")
        elif matched_class:
            matched_division = divisions_by_key.get((matched_class.id, div_name.lower()))
            if not matched_division:
                row_errors.append(f"Division '{div_name}' does not exist in '{matched_class.name}'.")
            elif selected_division and matched_division.id != selected_division.id:
                row_errors.append(
                    f"Division '{div_name}' does not match selected '{selected_division.name}'."
                )

        if not reg_no:
            row_errors.append("Register Number is required.")
        elif matched_class and matched_division:
            scoped_key = (matched_class.id, matched_division.id, reg_no.lower())
            if scoped_key in seen_scoped_keys:
                row_errors.append(
                    f"Duplicate Register Number '{reg_no}' in {matched_class.name} - {matched_division.name} within uploaded file."
                )
            elif scoped_key in existing_scoped_keys:
                row_errors.append(
                    f"Register Number '{reg_no}' already exists in {matched_class.name} - {matched_division.name}."
                )
            seen_scoped_keys.add(scoped_key)

        dob_val, dob_err = _parse_dob(raw_dob)
        if dob_err:
            row_errors.append(dob_err)

        if email:
            try:
                validate_email(email)
            except DjangoValidationError:
                row_errors.append(f"Invalid email address '{email}'.")

        display_row = {
            "row_number": row_num,
            "student_name": student_name,
            "register_number": reg_no,
            "class_name": class_name,
            "division_name": div_name,
            "date_of_birth": dob_val.isoformat() if dob_val else (str(raw_dob).strip() if raw_dob else ""),
            "phone": phone,
            "email": email,
        }

        if row_errors:
            invalid_rows.append({**display_row, "errors": row_errors})
        else:
            valid_rows.append(
                {
                    **display_row,
                    "school_class_id": matched_class.id,
                    "division_id": matched_division.id,
                    "dob_date": dob_val,
                }
            )

    return {
        "total_rows": len(valid_rows) + len(invalid_rows),
        "valid_count": len(valid_rows),
        "invalid_count": len(invalid_rows),
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
    }


def build_error_report_workbook(invalid_rows):
    """Build an .xlsx error report listing invalid rows and their validation errors."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Import Errors"

    headers = TEMPLATE_HEADERS + ["Errors"]
    header_fill = PatternFill(start_color="B91C1C", end_color="B91C1C", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = header_font
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = 24
    ws.column_dimensions["H"].width = 48

    for row in invalid_rows:
        ws.append(
            [
                row.get("student_name", ""),
                row.get("register_number", ""),
                row.get("class_name", ""),
                row.get("division_name", ""),
                row.get("date_of_birth", ""),
                row.get("phone", ""),
                row.get("email", ""),
                "; ".join(row.get("errors", [])),
            ]
        )

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
