from django.conf import settings
from django.db import models


class TimeEntry(models.Model):
    class Source(models.TextChoices):
        TIMER = "timer", "Timer"
        MANUAL = "manual", "Manual"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="time_entries",
    )
    project_name = models.CharField(max_length=255)
    task_name = models.CharField(max_length=255)
    work_date = models.DateField()
    duration_seconds = models.PositiveIntegerField()
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.TIMER)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-work_date", "-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "work_date"]),
            models.Index(fields=["work_date"]),
        ]

    def __str__(self):
        return f"{self.user_id}:{self.project_name}:{self.task_name}"

