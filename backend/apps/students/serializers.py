"""Serializers for Student management, enrollments, and bulk deletion."""

from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.academics.models import AcademicYear, Class, Division
from apps.accounts.models import StudentProfile

from .models import Student, StudentEnrollment

User = get_user_model()


class StudentEnrollmentSerializer(serializers.ModelSerializer):
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    school_class_name = serializers.CharField(source="school_class.name", read_only=True)
    division_name = serializers.CharField(source="division.name", read_only=True)

    class Meta:
        model = StudentEnrollment
        fields = [
            "id",
            "academic_year",
            "academic_year_name",
            "school_class",
            "school_class_name",
            "division",
            "division_name",
            "created_at",
        ]


class StudentSerializer(serializers.ModelSerializer):
    school_class_name = serializers.CharField(source="school_class.name", read_only=True)
    division_name = serializers.CharField(source="division.name", read_only=True)
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    must_change_password = serializers.BooleanField(
        source="student_profile.must_change_password",
        read_only=True,
    )
    enrollments = StudentEnrollmentSerializer(many=True, read_only=True)

    class Meta:
        model = Student
        fields = [
            "id",
            "full_name",
            "register_number",
            "school_class",
            "school_class_name",
            "division",
            "division_name",
            "academic_year",
            "academic_year_name",
            "date_of_birth",
            "gender",
            "phone",
            "email",
            "is_active",
            "must_change_password",
            "enrollments",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "school_class_name",
            "division_name",
            "academic_year_name",
            "must_change_password",
            "enrollments",
            "created_at",
            "updated_at",
        ]

    def validate_full_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Student name is required.")
        return cleaned

    def validate_register_number(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Register number is required.")
        return cleaned

    def validate(self, attrs):
        school_class = attrs.get("school_class", getattr(self.instance, "school_class", None))
        division = attrs.get("division", getattr(self.instance, "division", None))
        reg_no = attrs.get("register_number", getattr(self.instance, "register_number", ""))

        if division and school_class and division.school_class_id != school_class.id:
            raise serializers.ValidationError(
                {"division": "Selected division does not belong to the selected class."}
            )

        if school_class and division and reg_no:
            qs = Student.objects.filter(
                school_class=school_class,
                division=division,
                register_number__iexact=reg_no,
            )
            profile_qs = StudentProfile.objects.filter(
                school_class=school_class,
                division=division,
                register_number__iexact=reg_no,
            )
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
                profile_qs = profile_qs.exclude(pk=self.instance.student_profile_id)
            if qs.exists() or profile_qs.exists():
                raise serializers.ValidationError(
                    {
                        "register_number": (
                            f"A student with register number '{reg_no}' already exists in "
                            f"{school_class.name} - {division.name}."
                        )
                    }
                )
        return attrs


class BulkDeleteStudentsSerializer(serializers.Serializer):
    student_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )


class ClassDeleteStudentsSerializer(serializers.Serializer):
    school_class = serializers.PrimaryKeyRelatedField(queryset=Class.objects.all())
    division = serializers.PrimaryKeyRelatedField(
        queryset=Division.objects.all(),
        required=False,
        allow_null=True,
    )
    academic_year = serializers.PrimaryKeyRelatedField(
        queryset=AcademicYear.objects.all(),
        required=False,
        allow_null=True,
    )
    confirm_text = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        school_class = attrs["school_class"]
        division = attrs.get("division")
        if division and division.school_class_id != school_class.id:
            raise serializers.ValidationError(
                {"division": "Selected division does not belong to the selected class."}
            )
        if "confirm_text" in attrs and attrs["confirm_text"].strip() != "DELETE":
            raise serializers.ValidationError(
                {"confirm_text": "Type DELETE to confirm permanent deletion."}
            )
        return attrs
