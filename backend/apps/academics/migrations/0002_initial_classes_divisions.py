"""Data migration to seed initial Class 11 and Class 12 with divisions A-F."""

from django.db import migrations


def seed_initial_classes_and_divisions(apps, schema_editor):
    Class = apps.get_model("academics", "Class")
    Division = apps.get_model("academics", "Division")

    initial_classes = [
        {"name": "Class 11", "display_order": 11, "description": "Higher Secondary First Year"},
        {"name": "Class 12", "display_order": 12, "description": "Higher Secondary Second Year"},
    ]
    division_names = ["A", "B", "C", "D", "E", "F"]

    for cls_data in initial_classes:
        school_class, _ = Class.objects.get_or_create(
            name=cls_data["name"],
            defaults={
                "display_order": cls_data["display_order"],
                "description": cls_data["description"],
                "is_active": True,
            },
        )
        for div_name in division_names:
            Division.objects.get_or_create(
                school_class=school_class,
                name=div_name,
                defaults={"is_active": True},
            )


def reverse_seed(apps, schema_editor):
    Class = apps.get_model("academics", "Class")
    Class.objects.filter(name__in=["Class 11", "Class 12"]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("academics", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_initial_classes_and_divisions, reverse_seed),
    ]
