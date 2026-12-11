"""Serializers and validation for manual and batch marks entry."""

from rest_framework import serializers

from apps.examinations.models import ExamSubject
from apps.students.models import Student

from .models import Mark
from .services import parse_mark_input


class MarkSerializer(serializers.ModelSerializer):
    register_number = serializers.CharField(source="student.register_number", read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    subject_name = serializers.CharField(source="exam_subject.class_subject.subject.name", read_only=True)
    subject_code = serializers.CharField(source="exam_subject.class_subject.subject.code", read_only=True)
    max_marks = serializers.DecimalField(
        source="exam_subject.max_marks",
        max_digits=7,
        decimal_places=2,
        read_only=True,
    )
    display_value = serializers.CharField(read_only=True)

    class Meta:
        model = Mark
        fields = [
            "id",
            "student",
            "register_number",
            "student_name",
            "exam_subject",
            "subject_name",
            "subject_code",
            "max_marks",
            "status",
            "marks_obtained",
            "display_value",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "register_number",
            "student_name",
            "subject_name",
            "subject_code",
            "max_marks",
            "display_value",
            "created_at",
            "updated_at",
        ]


class SingleMarkInputSerializer(serializers.Serializer):
    student = serializers.PrimaryKeyRelatedField(queryset=Student.objects.select_related("school_class", "division"))
    exam_subject = serializers.PrimaryKeyRelatedField(
        queryset=ExamSubject.objects.select_related("examination", "class_subject")
    )
    value = serializers.CharField(allow_blank=True, allow_null=True, required=False, default="")

    def validate(self, attrs):
        student = attrs["student"]
        exam_subject = attrs["exam_subject"]
        cs = exam_subject.class_subject

        if (
            student.school_class_id != cs.school_class_id
            or student.division_id != cs.division_id
            or student.academic_year_id != exam_subject.examination.academic_year_id
        ):
            raise serializers.ValidationError(
                {"student": "Student does not belong to the examination subject's class, division, and academic year."}
            )

        status_val, marks_val, err = parse_mark_input(attrs.get("value"), exam_subject.max_marks)
        if err:
            raise serializers.ValidationError({"value": err})

        attrs["parsed_status"] = status_val
        attrs["parsed_marks"] = marks_val
        return attrs


class BatchMarkEntryItemSerializer(serializers.Serializer):
    student = serializers.PrimaryKeyRelatedField(queryset=Student.objects.all())
    value = serializers.CharField(allow_blank=True, allow_null=True, required=False, default="")


class BatchMarksSerializer(serializers.Serializer):
    exam_subject = serializers.PrimaryKeyRelatedField(
        queryset=ExamSubject.objects.select_related("examination", "class_subject")
    )
    entries = BatchMarkEntryItemSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        exam_subject = attrs["exam_subject"]
        cs = exam_subject.class_subject
        seen_students = set()
        parsed_entries = []
        row_errors = []

        for idx, item in enumerate(attrs["entries"]):
            student = item["student"]
            if student.id in seen_students:
                row_errors.append(f"Duplicate entry for student '{student.register_number}'.")
                continue
            seen_students.add(student.id)

            if (
                student.school_class_id != cs.school_class_id
                or student.division_id != cs.division_id
                or student.academic_year_id != exam_subject.examination.academic_year_id
            ):
                row_errors.append(
                    f"Student '{student.register_number}' does not belong to {cs.school_class.name} {cs.division.name}."
                )
                continue

            status_val, marks_val, err = parse_mark_input(item.get("value"), exam_subject.max_marks)
            if err:
                row_errors.append(f"{student.register_number}: {err}")
                continue

            parsed_entries.append(
                {
                    "student": student,
                    "exam_subject": exam_subject,
                    "status": status_val,
                    "marks_obtained": marks_val,
                }
            )

        if row_errors:
            raise serializers.ValidationError({"entries": row_errors})

        attrs["parsed_entries"] = parsed_entries
        return attrs
