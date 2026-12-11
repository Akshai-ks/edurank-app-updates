"""
Safe, non-destructive script to copy existing local student photos
(backend/media/student_photos/*) into a private Supabase Storage bucket.

Does NOT delete local files, does NOT modify Student.photo paths in PostgreSQL,
and skips existing remote objects unless --overwrite is explicitly passed.

Usage (from backend/ directory):
    ..\\.venv\\Scripts\\python.exe scripts\\migrate_photos_to_supabase.py --dry-run
    ..\\.venv\\Scripts\\python.exe scripts\\migrate_photos_to_supabase.py
"""

import argparse
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "school_result_system.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.core.files.base import ContentFile  # noqa: E402

from apps.students.models import Student  # noqa: E402
from school_result_system.storage import SupabasePrivateStorage  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Migrate local student photos to Supabase Storage.")
    parser.add_argument("--dry-run", action="store_true", help="Inspect local photos without uploading.")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite if object already exists remotely.")
    args = parser.parse_args()

    media_root = Path(settings.MEDIA_ROOT)
    students_with_photos = list(
        Student.objects.exclude(photo="").exclude(photo__isnull=True).order_by("id")
    )
    print(f"Found {len(students_with_photos)} student record(s) with photo paths in PostgreSQL.")

    local_ready = []
    missing_local = []
    for student in students_with_photos:
        rel_path = str(student.photo.name).lstrip("/").replace("\\", "/")
        local_path = media_root / rel_path
        if local_path.exists() and local_path.is_file():
            local_ready.append((student, rel_path, local_path, local_path.stat().st_size))
        else:
            missing_local.append((student, rel_path, local_path))

    print(f"Local files accessible: {len(local_ready)} | Missing locally: {len(missing_local)}")
    for student, rel_path, _, size in local_ready:
        print(f"  [READY] Student id={student.id} ({student.register_number}) -> {rel_path} ({size} bytes)")
    for student, rel_path, local_path in missing_local:
        print(f"  [MISSING LOCAL] Student id={student.id} ({student.register_number}) -> {local_path}")

    if args.dry_run:
        print("\nDRY-RUN complete. No remote uploads or modifications performed.")
        return

    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_key:
        print(
            "\nERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in backend/.env "
            "before uploading to Supabase Storage."
        )
        sys.exit(1)

    storage = SupabasePrivateStorage()
    copied = 0
    skipped_existing = 0
    failed = []

    for student, rel_path, local_path, _ in local_ready:
        try:
            already_exists = storage.exists(rel_path)
            if already_exists and not args.overwrite:
                signed_url = storage.url(rel_path)
                print(
                    f"  [SKIPPED EXISTING] Student id={student.id} ({student.register_number}) -> "
                    f"{rel_path} | signed_url_ok={bool(signed_url)}"
                )
                skipped_existing += 1
                continue

            raw_bytes = local_path.read_bytes()
            storage._save(rel_path, ContentFile(raw_bytes))
            exists_remote = storage.exists(rel_path)
            signed_url = storage.url(rel_path) if exists_remote else ""
            if not exists_remote or not signed_url:
                raise RuntimeError("Upload verification or signed URL generation failed.")
            print(
                f"  [COPIED] Student id={student.id} ({student.register_number}) -> {rel_path} "
                f"| remote_exists={exists_remote} | signed_url_ok={bool(signed_url)}"
            )
            copied += 1
        except Exception as exc:
            print(f"  [FAILED] Student id={student.id} ({student.register_number}) -> {rel_path}: {exc}")
            failed.append((student.id, rel_path, str(exc)))

    print(
        f"\nSummary: copied={copied}, skipped_existing={skipped_existing}, "
        f"missing_local={len(missing_local)}, failed={len(failed)}. Local files preserved."
    )
    if failed:
        print("Failed uploads:")
        for sid, rpath, err in failed:
            print(f"  - Student id={sid} ({rpath}): {err}")
        sys.exit(1)


if __name__ == "__main__":
    main()
