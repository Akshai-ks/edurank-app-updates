"""Serializers and validation for academic structure models."""

from rest_framework import serializers

from .models import AcademicYear, Class, ClassSubject, Division, Subject


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = [
            "id",
            "name",
            "start_date",
            "end_date",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value):
        cleaned = value.strip()
        qs = AcademicYear.objects.filter(name__iexact=cleaned)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("An academic year with this name already exists.")
        return cleaned

    def validate(self, attrs):
        start_date = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end_date = attrs.get("end_date", getattr(self.instance, "end_date", None))
        is_active = attrs.get("is_active", getattr(self.instance, "is_active", False))

        if start_date and end_date and end_date <= start_date:
            raise serializers.ValidationError({"end_date": "End date must be after start date."})

        if is_active:
            qs = AcademicYear.objects.filter(is_active=True)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {
                        "is_active": "Another academic year is already active. "
                        "Use the activate endpoint to switch active years."
                    }
                )
        return attrs


class ClassSerializer(serializers.ModelSerializer):
    divisions_count = serializers.IntegerField(source="divisions.count", read_only=True)

    class Meta:
        model = Class
        fields = [
            "id",
            "name",
            "display_order",
            "description",
            "is_active",
            "divisions_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "divisions_count", "created_at", "updated_at"]

    def validate_name(self, value):
        cleaned = value.strip()
        qs = Class.objects.filter(name__iexact=cleaned)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A class with this name already exists.")
        return cleaned


class DivisionSerializer(serializers.ModelSerializer):
    school_class_name = serializers.CharField(source="school_class.name", read_only=True)

    class Meta:
        model = Division
        fields = [
            "id",
            "school_class",
            "school_class_name",
            "name",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "school_class_name", "created_at", "updated_at"]

    def validate_name(self, value):
        return value.strip()

    def validate(self, attrs):
        school_class = attrs.get("school_class", getattr(self.instance, "school_class", None))
        name = attrs.get("name", getattr(self.instance, "name", "")).strip()
        if school_class and name:
            qs = Division.objects.filter(school_class=school_class, name__iexact=name)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"name": f"Division '{name}' already exists in {school_class.name}."}
                )
        return attrs


class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = [
            "id",
            "name",
            "code",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value):
        return value.strip()

    def validate_code(self, value):
        cleaned = value.strip().upper()
        qs = Subject.objects.filter(code__iexact=cleaned)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A subject with this code already exists.")
        return cleaned


class ClassSubjectSerializer(serializers.ModelSerializer):
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    school_class_name = serializers.CharField(source="school_class.name", read_only=True)
    division_name = serializers.CharField(source="division.name", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    subject_code = serializers.CharField(source="subject.code", read_only=True)

    class Meta:
        model = ClassSubject
        fields = [
            "id",
            "academic_year",
            "academic_year_name",
            "school_class",
            "school_class_name",
            "division",
            "division_name",
            "subject",
            "subject_name",
            "subject_code",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "academic_year_name",
            "school_class_name",
            "division_name",
            "subject_name",
            "subject_code",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        academic_year = attrs.get("academic_year", getattr(self.instance, "academic_year", None))
        school_class = attrs.get("school_class", getattr(self.instance, "school_class", None))
        division = attrs.get("division", getattr(self.instance, "division", None))
        subject = attrs.get("subject", getattr(self.instance, "subject", None))

        if division and school_class and division.school_class_id != school_class.id:
            raise serializers.ValidationError(
                {"division": "Selected division does not belong to the selected class."}
            )

        if academic_year and school_class and division and subject:
            qs = ClassSubject.objects.filter(
                academic_year=academic_year,
                school_class=school_class,
                division=division,
                subject=subject,
            )
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"subject": "This subject is already assigned to the selected class and division."}
                )

        return attrs


class BulkClassSubjectAssignSerializer(serializers.Serializer):
    """Validates assigning one or more subjects to a class and division for an academic year."""

    academic_year = serializers.PrimaryKeyRelatedField(
        queryset=AcademicYear.objects.all(),
        required=False,
        allow_null=True,
    )
    school_class = serializers.PrimaryKeyRelatedField(queryset=Class.objects.all())
    division = serializers.PrimaryKeyRelatedField(queryset=Division.objects.all())
    subject_ids = serializers.ListField(
        child=serializers.PrimaryKeyRelatedField(queryset=Subject.objects.all()),
        allow_empty=False,
    )
    is_active = serializers.BooleanField(default=True)

    def validate(self, attrs):
        academic_year = attrs.get("academic_year")
        if academic_year is None:
            academic_year = AcademicYear.objects.filter(is_active=True).first()
            if academic_year is None:
                raise serializers.ValidationError(
                    {"academic_year": "No active academic year found. Please create or activate one."}
                )
            attrs["academic_year"] = academic_year

        school_class = attrs["school_class"]
        division = attrs["division"]
        if division.school_class_id != school_class.id:
            raise serializers.ValidationError(
                {"division": "Selected division does not belong to the selected class."}
            )

        subjects = attrs["subject_ids"]
        unique_ids = []
        seen = set()
        for subj in subjects:
            if subj.id not in seen:
                seen.add(subj.id)
                unique_ids.append(subj)
        attrs["subject_ids"] = unique_ids

        existing = ClassSubject.objects.filter(
            academic_year=academic_year,
            school_class=school_class,
            division=division,
            subject__in=unique_ids,
        ).select_related("subject")
        if existing.exists():
            dup_names = ", ".join(cs.subject.name for cs in existing)
            raise serializers.ValidationError(
                {"subject_ids": f"Already assigned for this class/division/year: {dup_names}"}
            )

        return attrs


class SyncDivisionSubjectsSerializer(serializers.Serializer):
    """Validates synchronizing (replacing/updating) a division's subject combination."""

    academic_year = serializers.PrimaryKeyRelatedField(
        queryset=AcademicYear.objects.all(),
        required=False,
        allow_null=True,
    )
    school_class = serializers.PrimaryKeyRelatedField(queryset=Class.objects.all())
    division = serializers.PrimaryKeyRelatedField(queryset=Division.objects.all())
    subject_ids = serializers.ListField(
        child=serializers.PrimaryKeyRelatedField(queryset=Subject.objects.all()),
        allow_empty=True,
    )

    def validate(self, attrs):
        academic_year = attrs.get("academic_year")
        if academic_year is None:
            academic_year = AcademicYear.objects.filter(is_active=True).first()
            if academic_year is None:
                raise serializers.ValidationError(
                    {"academic_year": "No active academic year found."}
                )
            attrs["academic_year"] = academic_year

        if attrs["division"].school_class_id != attrs["school_class"].id:
            raise serializers.ValidationError(
                {"division": "Selected division does not belong to the selected class."}
            )

        # Deduplicate preserving order
        seen = set()
        unique_subjects = []
        for subj in attrs["subject_ids"]:
            if subj.id not in seen:
                seen.add(subj.id)
                unique_subjects.append(subj)
        attrs["subject_ids"] = unique_subjects
        return attrs
