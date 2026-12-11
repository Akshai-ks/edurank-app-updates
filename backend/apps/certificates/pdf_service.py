"""ReportLab PDF generation for individual student mark sheets/certificates and class reports."""

import os
from io import BytesIO

from django.conf import settings
from django.utils import timezone
from reportlab.graphics.shapes import Circle, Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.results.services import calculate_division_results, calculate_student_exam_result

SCHOOL_NAME = os.getenv("SCHOOL_NAME", "VIVEKODAYAM BHSS, THRISSUR")
SCHOOL_ADDRESS = os.getenv("SCHOOL_ADDRESS", "Thrissur, Kerala, India")
NAVY_DARK = colors.HexColor("#243447")
GOLD_ACCENT = colors.HexColor("#C59B27")
CREAM_BG = colors.HexColor("#FDFBF5")


def _school_logo_flowable():
    """Use the school logo image if present, otherwise a gold-and-navy vector crest."""
    logo_path = os.path.join(settings.BASE_DIR.parent, "frontend", "assets", "logo.png")
    if os.path.exists(logo_path):
        img = Image(logo_path, width=54, height=54)
        img.hAlign = "CENTER"
        return img

    d = Drawing(54, 54)
    d.add(Circle(27, 27, 25, fillColor=CREAM_BG, strokeColor=GOLD_ACCENT, strokeWidth=2))
    d.add(Circle(27, 27, 20, fillColor=NAVY_DARK, strokeColor=GOLD_ACCENT, strokeWidth=1))
    d.add(String(27, 23, "VB", textAnchor="middle", fontName="Times-Bold", fontSize=14, fillColor=GOLD_ACCENT))
    d.hAlign = "CENTER"
    return d


def _draw_certificate_frame(canvas, doc):
    """Paint the cream background, dark navy outer frame, and gold inner border on A4."""
    canvas.saveState()
    page_w, page_h = A4
    margin_outer = 12 * mm
    margin_inner = 17 * mm

    canvas.setFillColor(CREAM_BG)
    canvas.rect(
        margin_outer,
        margin_outer,
        page_w - 2 * margin_outer,
        page_h - 2 * margin_outer,
        stroke=0,
        fill=1,
    )

    canvas.setStrokeColor(NAVY_DARK)
    canvas.setLineWidth(2.2)
    canvas.rect(
        margin_outer,
        margin_outer,
        page_w - 2 * margin_outer,
        page_h - 2 * margin_outer,
        stroke=1,
        fill=0,
    )

    canvas.setStrokeColor(GOLD_ACCENT)
    canvas.setLineWidth(1.1)
    canvas.rect(
        margin_inner,
        margin_inner,
        page_w - 2 * margin_inner,
        page_h - 2 * margin_inner,
        stroke=1,
        fill=0,
    )
    canvas.restoreState()


def _pill_badge(text):
    """Render a dark navy rounded pill badge matching the reference certificate."""
    w = max(170, min(320, len(text) * 7 + 44))
    d = Drawing(w, 26)
    d.add(Rect(0, 2, w, 22, rx=11, ry=11, fillColor=NAVY_DARK, strokeColor=NAVY_DARK, strokeWidth=0))
    d.add(String(w / 2, 9, text, textAnchor="middle", fontName="Times-Bold", fontSize=9.5, fillColor=colors.white))
    d.hAlign = "CENTER"
    return d


def _fmt_num(val):
    if val is None:
        return "—"
    try:
        f = float(val)
        return str(int(f)) if f.is_integer() else f"{f:.2f}"
    except (TypeError, ValueError):
        return str(val)


def generate_student_certificate_pdf(student, examination, certificate=None):
    """Generate an A4 PDF Academic Achievement / Result Certificate matching the reference design."""
    calc = calculate_student_exam_result(student, examination)
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=26 * mm,
        rightMargin=26 * mm,
        topMargin=24 * mm,
        bottomMargin=24 * mm,
    )

    styles = getSampleStyleSheet()
    school_title_style = ParagraphStyle(
        "CertSchoolTitle",
        parent=styles["Heading1"],
        fontName="Times-Bold",
        fontSize=17.5,
        leading=21,
        alignment=1,
        textColor=NAVY_DARK,
        spaceAfter=4,
    )
    cert_sub_style = ParagraphStyle(
        "CertSubTitle",
        parent=styles["Normal"],
        fontName="Times-Bold",
        fontSize=11.5,
        leading=15,
        alignment=1,
        textColor=GOLD_ACCENT,
        spaceAfter=8,
    )
    meta_note_style = ParagraphStyle(
        "CertMetaNote",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=8.5,
        alignment=1,
        textColor=colors.HexColor("#475569"),
        spaceAfter=6,
    )

    elements = []
    elements.append(_school_logo_flowable())
    elements.append(Spacer(1, 8))
    elements.append(Paragraph(SCHOOL_NAME.upper(), school_title_style))
    elements.append(Paragraph("A C A D E M I C &nbsp; A C H I E V E M E N T &nbsp; C E R T I F I C A T E", cert_sub_style))

    badge_label = f"{examination.name.upper()}  •  {str(calc['result_status']).upper()}"
    elements.append(_pill_badge(badge_label))
    elements.append(Spacer(1, 14))

    # 2-column underlined info grid
    total_str = f"{_fmt_num(calc['total_marks_obtained'])} / {_fmt_num(calc['total_max_marks'])}"
    pct_grade = f"{calc['percentage']:.2f}%  (Grade: {calc['grade']})"
    info_data = [
        [f"Name: {student.full_name}", "", f"Reg No: {student.register_number}"],
        [f"Class: {examination.school_class.name} - {student.division.name}", "", f"Total: {total_str}"],
        [f"Examination: {examination.name}", "", f"Percentage: {pct_grade}"],
    ]
    info_table = Table(info_data, colWidths=[210, 22, 210])
    info_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "Times-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10.5),
                ("TEXTCOLOR", (0, 0), (-1, -1), NAVY_DARK),
                ("LINEBELOW", (0, 0), (0, -1), 0.6, colors.HexColor("#CBD5E1")),
                ("LINEBELOW", (2, 0), (2, -1), 0.6, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    elements.append(info_table)
    elements.append(Spacer(1, 16))

    # Subject-wise marks table matching reference header & clean grid
    subj_rows = [["SUBJECT", "MAX MARKS", "MARKS OBTAINED", "STATUS"]]
    for s in calc["subjects"]:
        marks_str = "Absent" if s["status"] == "absent" else _fmt_num(s["display_marks"])
        subj_status = (
            "Absent"
            if s["status"] == "absent"
            else ("Pass" if s["passed"] is True else ("Fail" if s["passed"] is False else "—"))
        )
        subj_rows.append(
            [
                s["subject_name"],
                _fmt_num(s["max_marks"]),
                marks_str,
                subj_status,
            ]
        )

    subj_table = Table(subj_rows, colWidths=[192, 85, 95, 70])
    subj_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY_DARK),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9.5),
                ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                ("FONTNAME", (0, 1), (-1, -1), "Times-Roman"),
                ("FONTSIZE", (0, 1), (-1, -1), 10.5),
                ("TEXTCOLOR", (0, 1), (-1, -1), colors.HexColor("#0F172A")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(subj_table)
    elements.append(Spacer(1, 38))

    # Signature lines matching reference footer
    sig_table = Table(
        [
            ["____________________________", "____________________________"],
            ["Controller of Exams", "Principal"],
        ],
        colWidths=[221, 221],
    )
    sig_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTNAME", (0, 0), (-1, -1), "Times-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("TEXTCOLOR", (0, 0), (-1, -1), NAVY_DARK),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    elements.append(sig_table)

    doc.build(elements, onFirstPage=_draw_certificate_frame, onLaterPages=_draw_certificate_frame)
    buffer.seek(0)
    return buffer


def generate_class_report_pdf(examination, division):
    """Generate a class-wise summary PDF report for teachers."""
    data = calculate_division_results(examination, division)
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>{SCHOOL_NAME}</b> — Class-wise Result Report", styles["Heading2"]),
        Paragraph(
            f"{examination.name} | {examination.academic_year.name} | "
            f"{examination.school_class.name} - Division {division.name}",
            styles["Normal"],
        ),
        Spacer(1, 10),
    ]

    rows = data["results"]
    if not rows:
        elements.append(Paragraph("No student records found.", styles["Normal"]))
    else:
        subj_headers = [s["subject_code"] for s in rows[0]["subjects"]]
        table_data = [["Reg No", "Student Name"] + subj_headers + ["Total", "Max", "%", "Grade", "Status"]]
        for r in rows:
            subj_cells = [s["display_marks"] for s in r["subjects"]]
            table_data.append(
                [r["register_number"], r["student_name"]]
                + subj_cells
                + [
                    str(r["total_marks_obtained"]),
                    str(r["total_max_marks"]),
                    f"{r['percentage']:.2f}%",
                    r["grade"],
                    r["result_status"],
                ]
            )
        t = Table(table_data)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E40AF")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elements.append(t)

    doc.build(elements)
    buffer.seek(0)
    return buffer
