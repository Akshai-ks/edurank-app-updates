"""
Safe, non-destructive SQLite-to-PostgreSQL data migration script for EduRank.

Usage (from backend/ directory, after setting DATABASE_URL in backend/.env):
    ..\.venv\Scripts\python.exe scripts\migrate_sqlite_to_postgres.py
"""

import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "school_result_system.settings")

import django  # noqa: E402

django.setup()

from django.apps import apps  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import connection, transaction  # noqa: E402

MODELS_TO_VERIFY = [
    "auth.User",
    "authtoken.Token",
    "token_blacklist.OutstandingToken",
    "accounts.TeacherProfile",
    "accounts.StudentProfile",
    "academics.AcademicYear",
    "academics.Class",
    "academics.Division",
    "academics.Subject",
    "academics.ClassSubject",
    "students.Student",
    "students.StudentEnrollment",
    "examinations.ExaminationType",
    "examinations.GradingScale",
    "examinations.GradeRule",
    "examinations.Examination",
    "examinations.ExamSubject",
    "marks.Mark",
    "results.ResultRuleConfig",
    "results.ResultPublication",
    "notifications.Notification",
    "notifications.NotificationRecipient",
    "notifications.TeacherNotificationRecipient",
    "certificates.Certificate",
    "activity_logs.ActivityLog",
]


def main():
    sqlite_path = BASE_DIR / "db.sqlite3"
    if not sqlite_path.exists():
        print(f"ERROR: Source SQLite database not found at {sqlite_path}")
        sys.exit(1)

    if connection.vendor != "postgresql":
        print(
            "ERROR: Active database is not PostgreSQL (current vendor: "
            f"{connection.vendor}). Set DATABASE_URL in backend/.env first."
        )
        sys.exit(1)

    print("1. Checking PostgreSQL connection and applying Django migrations...")
    connection.ensure_connection()
    call_command("migrate", interactive=False, verbosity=1)

    # Check if PostgreSQL already has domain records (avoid accidental duplicate/overwrite)
    User = apps.get_model("auth", "User")
    Student = apps.get_model("students", "Student")
    if Student.objects.exists() or User.objects.exists():
        print(
            f"ABORTED: Target PostgreSQL database already contains "
            f"{User.objects.count()} User(s) and {Student.objects.count()} Student(s). "
            "Clear or use an empty target database before running this migration."
        )
        sys.exit(1)

    # Note: Django migrations seed initial Class/Division/ExamType/GradingScale rows.
    # Clear those seeded rows first so primary keys from SQLite are preserved 1:1.
    print("2. Preparing PostgreSQL tables to preserve exact SQLite primary keys...")
    with transaction.atomic():
        for label in (
            "examinations.GradeRule",
            "examinations.GradingScale",
            "examinations.ExaminationType",
            "academics.Division",
            "academics.Class",
        ):
            apps.get_model(label).objects.all().delete()

    # Dump data from SQLite in an isolated subprocess with DATABASE_URL cleared
    print("3. Exporting existing records from db.sqlite3 (read-only)...")
    env_sqlite = os.environ.copy()
    env_sqlite["DATABASE_URL"] = ""

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        dump_path = Path(tmp.name)

    try:
        dump_cmd = [
            sys.executable,
            str(BASE_DIR / "manage.py"),
            "dumpdata",
            "--natural-foreign",
            "--natural-primary",
            "--exclude",
            "contenttypes",
            "--exclude",
            "auth.permission",
            "--exclude",
            "sessions",
            "--output",
            str(dump_path),
        ]
        res = subprocess.run(dump_cmd, cwd=str(BASE_DIR), env=env_sqlite, capture_output=True, text=True)
        if res.returncode != 0:
            print("ERROR dumping SQLite data:", res.stderr or res.stdout)
            sys.exit(1)

        print("4. Loading data into Supabase PostgreSQL...")
        with transaction.atomic():
            call_command("loaddata", str(dump_path), verbosity=1)

        print("5. Resetting PostgreSQL primary-key sequences...")
        app_labels = [
            "auth",
            "authtoken",
            "token_blacklist",
            "accounts",
            "academics",
            "students",
            "examinations",
            "marks",
            "results",
            "notifications",
            "certificates",
            "activity_logs",
        ]
        sql_buf = io.StringIO()
        call_command("sqlsequencereset", *app_labels, stdout=sql_buf, no_color=True)
        reset_sql = sql_buf.getvalue().strip()
        if reset_sql:
            with connection.cursor() as cursor:
                cursor.execute(reset_sql)
    finally:
        if dump_path.exists():
            dump_path.unlink()

    print("\n6. Verification — PostgreSQL record counts:")
    for label in MODELS_TO_VERIFY:
        model = apps.get_model(label)
        print(f"   {label}: {model.objects.count()}")

    print("\nSUCCESS: SQLite data migrated to Supabase PostgreSQL cleanly.")


if __name__ == "__main__":
    main()
