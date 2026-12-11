"""Management command for authorized Teacher account creation (no public registration)."""

from django.core.management.base import BaseCommand, CommandError

from apps.accounts.services import create_teacher_account


class Command(BaseCommand):
    help = "Create an authorized Teacher account."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--password", required=True)
        parser.add_argument("--first-name", default="")
        parser.add_argument("--last-name", default="")
        parser.add_argument("--email", default="")
        parser.add_argument("--employee-id", default=None)
        parser.add_argument("--department", default="")

    def handle(self, *args, **options):
        try:
            user, profile = create_teacher_account(
                username=options["username"],
                password=options["password"],
                first_name=options["first_name"],
                last_name=options["last_name"],
                email=options["email"],
                employee_id=options["employee_id"],
                department=options["department"],
            )
        except Exception as exc:
            raise CommandError(f"Failed to create teacher account: {exc}") from exc

        self.stdout.write(
            self.style.SUCCESS(f"Created teacher account '{user.username}' (profile id={profile.id}).")
        )
