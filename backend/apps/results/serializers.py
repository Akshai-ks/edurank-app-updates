"""Serializers for ResultRuleConfig and ResultPublication."""

from rest_framework import serializers

from .models import ResultPublication, ResultRuleConfig


class ResultRuleConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResultRuleConfig
        fields = [
            "id",
            "name",
            "is_default",
            "include_absent_in_max_marks",
            "absent_fails_subject",
            "allow_publish_with_incomplete",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class ResultPublicationSerializer(serializers.ModelSerializer):
    examination_name = serializers.CharField(source="examination.name", read_only=True)
    division_name = serializers.CharField(source="division.name", read_only=True)

    class Meta:
        model = ResultPublication
        fields = [
            "id",
            "examination",
            "examination_name",
            "division",
            "division_name",
            "status",
            "published_at",
            "unpublished_at",
            "updated_at",
        ]
