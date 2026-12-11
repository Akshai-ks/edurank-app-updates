"""Serializers for Teacher and Student authentication and profile management."""

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.academics.models import Class, Division

from .models import StudentProfile, TeacherProfile

User = get_user_model()


class TeacherLoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        identifier = attrs["username"].strip()
        password = attrs["password"]

        # Allow login by username or unique email
        lookup_username = identifier
        if "@" in identifier:
            matched = User.objects.filter(email__iexact=identifier).first()
            if matched:
                lookup_username = matched.username

        user = authenticate(username=lookup_username, password=password)
        if not user or not user.is_active:
            raise serializers.ValidationError("Invalid teacher credentials.")

        if not hasattr(user, "teacher_profile") or not user.teacher_profile.is_active:
            raise serializers.ValidationError("Invalid teacher credentials.")

        attrs["user"] = user
        return attrs


class StudentLoginSerializer(serializers.Serializer):
    class_id = serializers.IntegerField()
    division_id = serializers.IntegerField()
    register_number = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        reg_no = attrs["register_number"].strip()
        password = attrs["password"]
        class_id = attrs["class_id"]
        division_id = attrs["division_id"]

        # Identify the student strictly by (class_id, division_id, register_number)
        profile = (
            StudentProfile.objects.select_related("user")
            .filter(
                school_class_id=class_id,
                division_id=division_id,
                register_number__iexact=reg_no,
                is_active=True,
            )
            .first()
        )
        if not profile or not profile.user or not profile.user.is_active:
            raise serializers.ValidationError("Invalid student credentials.")

        if not profile.user.check_password(password):
            raise serializers.ValidationError("Invalid student credentials.")

        attrs["user"] = profile.user
        attrs["profile"] = profile
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_current_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "New password and confirmation do not match."}
            )
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError(
                {"new_password": "New password must be different from your current password."}
            )
        validate_password(attrs["new_password"], user=self.context["request"].user)
        return attrs


class TeacherSelfResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class TeacherResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "New password and confirmation do not match."}
            )
        return attrs


class TeacherStudentResetSerializer(serializers.Serializer):
    register_number = serializers.CharField()
    class_id = serializers.IntegerField(required=False)
    division_id = serializers.IntegerField(required=False)


class ProfileUpdateSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    department = serializers.CharField(max_length=100, required=False, allow_blank=True)


def build_user_payload(user, request=None):
    """Build safe user profile payload without exposing sensitive fields."""
    full_name = user.get_full_name().strip() or user.username
    base = {
        "id": user.id,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "full_name": full_name,
        "email": user.email,
    }
    if hasattr(user, "teacher_profile"):
        tp = user.teacher_profile
        return {
            **base,
            "role": "teacher",
            "employee_id": tp.employee_id,
            "phone": tp.phone,
            "department": tp.department,
            "must_change_password": False,
        }
    if hasattr(user, "student_profile"):
        sp = user.student_profile
        student_rec = getattr(sp, "student_record", None)
        photo_url = None
        if student_rec and student_rec.photo:
            photo_url = (
                request.build_absolute_uri(student_rec.photo.url)
                if request is not None
                else student_rec.photo.url
            )
        return {
            **base,
            "role": "student",
            "register_number": sp.register_number,
            "school_class": sp.school_class_id,
            "school_class_name": sp.school_class.name,
            "division": sp.division_id,
            "division_name": sp.division.name,
            "academic_year": sp.academic_year_id,
            "academic_year_name": sp.academic_year.name if sp.academic_year else None,
            "photo_url": photo_url,
            "must_change_password": sp.must_change_password,
        }
    return {**base, "role": "unknown", "must_change_password": False}
