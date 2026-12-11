"""Serializers and validation for Examinations, ExamSubjects, ExaminationTypes, and Grading."""

from rest_framework import serializers

from apps.academics.models import ClassSubject
from apps.academics.serializers import ClassSubjectSerializer

from .models import Examination, ExaminationType, ExamSubject, GradeRule, GradingScale


class ExaminationTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExaminationType
        fields = ["id", "name", "code", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value):
        cleaned = value.strip()
        qs = ExaminationType.objects.filter(name__iexact=cleaned)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("An examination type with this name already exists.")
        return cleaned

    def validate_code(self, value):
        cleaned = value.strip().upper().replace(" ", "_")
        qs = ExaminationType.objects.filter(code__iexact=cleaned)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("An examination type with this code already exists.")
        return cleaned


class GradeRuleSerializer(serializers.ModelSerializer):
    grading_scale_name = serializers.CharField(source="grading_scale.name", read_only=True)

    class Meta:
        model = GradeRule
        fields = [
            "id",
            "grading_scale",
            "grading_scale_name",
            "grade_name",
            "min_percentage",
            "max_percentage",
            "description",
        ]
        read_only_fields = ["id", "grading_scale_name"]

    def validate_grade_name(self, value):
        return value.strip()

    def validate(self, attrs):
        scale = attrs.get("grading_scale", getattr(self.instance, "grading_scale", None))
        grade_name = attrs.get("grade_name", getattr(self.instance, "grade_name", "")).strip()
        min_p = attrs.get("min_percentage", getattr(self.instance, "min_percentage", None))
        max_p = attrs.get("max_percentage", getattr(self.instance, "max_percentage", None))

        if min_p is not None and max_p is not None:
            if min_p < 0 or max_p > 100:
                raise serializers.ValidationError("Percentages must be between 0 and 100.")
            if min_p > max_p:
                raise serializers.ValidationError(
                    {"min_percentage": "Minimum percentage cannot exceed maximum percentage."}
                )

        if scale and grade_name:
            qs = GradeRule.objects.filter(grading_scale=scale, grade_name__iexact=grade_name)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"grade_name": f"Grade '{grade_name}' already exists in this scale."}
                )

            if min_p is not None and max_p is not None:
                overlap_qs = GradeRule.objects.filter(
                    grading_scale=scale,
                    min_percentage__lte=max_p,
                    max_percentage__gte=min_p,
                )
                if self.instance:
                    overlap_qs = overlap_qs.exclude(pk=self.instance.pk)
                if overlap_qs.exists():
                    raise serializers.ValidationError(
                        "Percentage range overlaps with an existing grade rule in this scale."
                    )

        return attrs


class GradingScaleSerializer(serializers.ModelSerializer):
    rules = GradeRuleSerializer(many=True, read_only=True)

    class Meta:
        model = GradingScale
        fields = [
            "id",
            "name",
            "description",
            "is_default",
            "is_active",
            "rules",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "rules", "created_at", "updated_at"]

    def validate_name(self, value):
        cleaned = value.strip()
        qs = GradingScale.objects.filter(name__iexact=cleaned)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A grading scale with this name already exists.")
        return cleaned


class ExaminationSerializer(serializers.ModelSerializer):
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    school_class_name = serializers.CharField(source="school_class.name", read_only=True)
    exam_type_name = serializers.CharField(source="exam_type.name", read_only=True)
    grading_scale_name = serializers.CharField(source="grading_scale.name", read_only=True)
    division_names = serializers.SerializerMethodField()
    exam_subjects_count = serializers.IntegerField(source="exam_subjects.count", read_only=True)

    class Meta:
        model = Examination
        fields = [
            "id",
            "name",
            "academic_year",
            "academic_year_name",
            "school_class",
            "school_class_name",
            "divisions",
            "division_names",
            "exam_type",
            "exam_type_name",
            "grading_scale",
            "grading_scale_name",
            "start_date",
            "end_date",
            "publication_status",
            "exam_subjects_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "academic_year_name",
            "school_class_name",
            "exam_type_name",
            "grading_scale_name",
            "division_names",
            "exam_subjects_count",
            "created_at",
            "updated_at",
        ]

    def get_division_names(self, obj):
        return list(obj.divisions.order_by("name").values_list("name", flat=True))

    def validate_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Examination name is required.")
        return cleaned

    def validate(self, attrs):
        name = attrs.get("name", getattr(self.instance, "name", "")).strip()
        academic_year = attrs.get("academic_year", getattr(self.instance, "academic_year", None))
        school_class = attrs.get("school_class", getattr(self.instance, "school_class", None))
        divisions = attrs.get("divisions")
        start_date = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end_date = attrs.get("end_date", getattr(self.instance, "end_date", None))

        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError(
                {"end_date": "End date cannot be earlier than start date."}
            )

        if divisions is not None:
            if not divisions:
                raise serializers.ValidationError(
                    {"divisions": "Select at least one applicable division."}
                )
            for div in divisions:
                if school_class and div.school_class_id != school_class.id:
                    raise serializers.ValidationError(
                        {"divisions": f"Division '{div.name}' does not belong to {school_class.name}."}
                    )

        if name and academic_year and school_class:
            qs = Examination.objects.filter(
                name__iexact=name,
                academic_year=academic_year,
                school_class=school_class,
            )
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"name": "An examination with this name already exists for this class and academic year."}
                )

        return attrs


class ExamSubjectSerializer(serializers.ModelSerializer):
    examination_name = serializers.CharField(source="examination.name", read_only=True)
    division_id = serializers.IntegerField(source="class_subject.division_id", read_only=True)
    division_name = serializers.CharField(source="class_subject.division.name", read_only=True)
    subject_id = serializers.IntegerField(source="class_subject.subject_id", read_only=True)
    subject_name = serializers.CharField(source="class_subject.subject.name", read_only=True)
    subject_code = serializers.CharField(source="class_subject.subject.code", read_only=True)

    class Meta:
        model = ExamSubject
        fields = [
            "id",
            "examination",
            "examination_name",
            "class_subject",
            "division_id",
            "division_name",
            "subject_id",
            "subject_name",
            "subject_code",
            "max_marks",
            "pass_marks",
            "is_compulsory",
            "result_rules",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "examination_name",
            "division_id",
            "division_name",
            "subject_id",
            "subject_name",
            "subject_code",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        examination = attrs.get("examination", getattr(self.instance, "examination", None))
        class_subject = attrs.get("class_subject", getattr(self.instance, "class_subject", None))
        max_marks = attrs.get("max_marks", getattr(self.instance, "max_marks", None))
        pass_marks = attrs.get("pass_marks", getattr(self.instance, "pass_marks", None))

        if max_marks is not None and max_marks <= 0:
            raise serializers.ValidationError(
                {"max_marks": "Maximum marks must be greater than zero."}
            )
        if pass_marks is not None:
            if pass_marks < 0:
                raise serializers.ValidationError({"pass_marks": "Pass marks cannot be negative."})
            if max_marks is not None and pass_marks > max_marks:
                raise serializers.ValidationError(
                    {"pass_marks": "Pass marks must not exceed maximum marks."}
                )

        if examination and class_subject:
            if class_subject.academic_year_id != examination.academic_year_id:
                raise serializers.ValidationError(
                    {"class_subject": "Subject assignment academic year does not match the examination."}
                )
            if class_subject.school_class_id != examination.school_class_id:
                raise serializers.ValidationError(
                    {"class_subject": "Subject assignment class does not match the examination."}
                )
            if not examination.divisions.filter(pk=class_subject.division_id).exists():
                raise serializers.ValidationError(
                    {"class_subject": "Subject assignment division is not included in this examination."}
                )
            if not class_subject.is_active or not class_subject.subject.is_active:
                raise serializers.ValidationError(
                    {"class_subject": "Selected class subject or subject is disabled."}
                )

            dup = ExamSubject.objects.filter(
                examination=examination,
                class_subject=class_subject,
            )
            if self.instance:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                raise serializers.ValidationError(
                    {"class_subject": "This subject is already configured for this examination."}
                )

        return attrs
