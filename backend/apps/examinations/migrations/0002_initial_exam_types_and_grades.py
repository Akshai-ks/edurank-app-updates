"""Data migration to seed configurable examination types and a default grading scale."""

from decimal import Decimal
from django.db import migrations


def seed_exam_types_and_grades(apps, schema_editor):
    ExaminationType = apps.get_model("examinations", "ExaminationType")
    GradingScale = apps.get_model("examinations", "GradingScale")
    GradeRule = apps.get_model("examinations", "GradeRule")

    exam_types = [
        ("First Terminal", "FIRST_TERM"),
        ("Second Terminal", "SECOND_TERM"),
        ("Christmas Examination", "CHRISTMAS"),
        ("Annual Examination", "ANNUAL"),
        ("Model Examination", "MODEL"),
        ("Internal Examination", "INTERNAL"),
    ]
    for name, code in exam_types:
        ExaminationType.objects.get_or_create(
            code=code,
            defaults={"name": name, "is_active": True},
        )

    scale, _ = GradingScale.objects.get_or_create(
        name="Standard Percentage Scale",
        defaults={
            "description": "Default configurable percentage-based grading scale",
            "is_default": True,
            "is_active": True,
        },
    )
    default_rules = [
        ("A+", Decimal("90.00"), Decimal("100.00"), "Outstanding"),
        ("A", Decimal("80.00"), Decimal("89.99"), "Excellent"),
        ("B+", Decimal("70.00"), Decimal("79.99"), "Very Good"),
        ("B", Decimal("60.00"), Decimal("69.99"), "Good"),
        ("C", Decimal("50.00"), Decimal("59.99"), "Satisfactory"),
        ("D", Decimal("40.00"), Decimal("49.99"), "Pass"),
        ("F", Decimal("0.00"), Decimal("39.99"), "Needs Improvement"),
    ]
    for grade_name, min_p, max_p, desc in default_rules:
        GradeRule.objects.get_or_create(
            grading_scale=scale,
            grade_name=grade_name,
            defaults={
                "min_percentage": min_p,
                "max_percentage": max_p,
                "description": desc,
            },
        )


def reverse_seed(apps, schema_editor):
    ExaminationType = apps.get_model("examinations", "ExaminationType")
    GradingScale = apps.get_model("examinations", "GradingScale")
    ExaminationType.objects.filter(
        code__in=["FIRST_TERM", "SECOND_TERM", "CHRISTMAS", "ANNUAL", "MODEL", "INTERNAL"]
    ).delete()
    GradingScale.objects.filter(name="Standard Percentage Scale").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("examinations", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_exam_types_and_grades, reverse_seed),
    ]
