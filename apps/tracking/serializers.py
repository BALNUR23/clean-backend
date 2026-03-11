from rest_framework import serializers

from .models import TimeEntry


class TimeEntrySerializer(serializers.ModelSerializer):
    user_full_name = serializers.SerializerMethodField()

    class Meta:
        model = TimeEntry
        fields = [
            "id",
            "user",
            "user_full_name",
            "project_name",
            "task_name",
            "work_date",
            "duration_seconds",
            "source",
            "started_at",
            "ended_at",
            "comment",
            "created_at",
        ]
        read_only_fields = ["id", "user", "user_full_name", "created_at"]

    def get_user_full_name(self, obj):
        full_name = f"{obj.user.first_name} {obj.user.last_name}".strip()
        return full_name or obj.user.username


class TimeEntryCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimeEntry
        fields = [
            "project_name",
            "task_name",
            "work_date",
            "duration_seconds",
            "source",
            "started_at",
            "ended_at",
            "comment",
        ]

    def validate_duration_seconds(self, value):
        if value <= 0:
            raise serializers.ValidationError("Duration must be greater than zero.")
        if value > 24 * 60 * 60:
            raise serializers.ValidationError("Duration is too large.")
        return value

    def validate(self, attrs):
        started_at = attrs.get("started_at")
        ended_at = attrs.get("ended_at")
        if started_at and ended_at and ended_at < started_at:
            raise serializers.ValidationError({"ended_at": "End time must be after start time."})
        return attrs

