"""Account creation, temporary password generation, and password reset services."""

import hashlib
import re
import secrets
import string

from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework.authtoken.models import Token

from .models import StudentProfile, TeacherProfile

User = get_user_model()


def generate_temporary_password(length=10):
    """Generate a cryptographically random temporary password meeting complexity rules."""
    upper = string.ascii_uppercase
    lower = string.ascii_lowercase
    digits = string.digits
    symbols = "@#$!%*?"
    all_chars = upper + lower + digits + symbols

    required = [
        secrets.choice(upper),
        secrets.choice(lower),
        secrets.choice(digits),
        secrets.choice(symbols),
    ]
    rest = [secrets.choice(all_chars) for _ in range(max(length - len(required), 4))]
    chars = required + rest
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


@transaction.atomic
def create_teacher_account(
    username,
    password,
    first_name="",
    last_name="",
    email="",
    employee_id=None,
    phone="",
    department="",
):
    """Authorized creation of a Teacher account and linked TeacherProfile."""
    user = User.objects.create_user(
        username=username.strip(),
        password=password,
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        email=email.strip(),
    )
    profile = TeacherProfile.objects.create(
        user=user,
        employee_id=employee_id.strip() if employee_id else None,
        phone=phone.strip(),
        department=department.strip(),
    )
    return user, profile


def build_student_username(school_class_id, division_id, register_number, exclude_user_id=None):
    """Build a globally unique Django User.username scoped to (class, division, register_number)."""
    safe_reg = re.sub(r"[^A-Za-z0-9_.+-]", "_", register_number.strip().lower())
    base = f"stu_c{school_class_id}_d{division_id}_{safe_reg}"
    if len(base) > 135:
        digest = hashlib.sha1(register_number.strip().lower().encode("utf-8")).hexdigest()[:10]
        base = f"stu_c{school_class_id}_d{division_id}_{digest}"
    candidate = base
    suffix = 1
    while True:
        qs = User.objects.filter(username__iexact=candidate)
        if exclude_user_id is not None:
            qs = qs.exclude(pk=exclude_user_id)
        if not qs.exists():
            return candidate
        candidate = f"{base[:135]}_{suffix}"
        suffix += 1


@transaction.atomic
def create_student_account(
    register_number,
    school_class,
    division,
    first_name="",
    last_name="",
    email="",
    academic_year=None,
):
    """Create a Student User (scoped username) with hashed password '<reg>@<reg>'."""
    reg_no = register_number.strip()
    generated_password = f"{reg_no}@{reg_no}"
    scoped_username = build_student_username(school_class.id, division.id, reg_no)
    user = User(
        username=scoped_username,
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        email=email.strip(),
    )
    user.set_password(generated_password)
    user.save()
    profile = StudentProfile.objects.create(
        user=user,
        register_number=reg_no,
        school_class=school_class,
        division=division,
        academic_year=academic_year,
        must_change_password=True,
    )
    return user, profile, generated_password


@transaction.atomic
def reset_student_password(student_profile):
    """Generate a new temporary password for a student and require password change on next login."""
    temp_password = generate_temporary_password()
    user = student_profile.user
    user.set_password(temp_password)
    user.save(update_fields=["password"])

    student_profile.must_change_password = True
    student_profile.save(update_fields=["must_change_password", "updated_at"])

    Token.objects.filter(user=user).delete()
    return temp_password
