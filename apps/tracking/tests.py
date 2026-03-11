from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Role, User
from .models import TimeEntry


class TrackingApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.employee_role, _ = Role.objects.get_or_create(
            name=Role.Name.EMPLOYEE,
            defaults={"level": Role.Level.EMPLOYEE},
        )
        self.teamlead_role, _ = Role.objects.get_or_create(
            name=Role.Name.TEAMLEAD,
            defaults={"level": Role.Level.TEAMLEAD},
        )
        self.employee = User.objects.create_user(
            username="tracking_employee",
            password="StrongPass123!",
            role=self.employee_role,
        )
        self.lead = User.objects.create_user(
            username="tracking_lead",
            password="StrongPass123!",
            role=self.teamlead_role,
        )
        self.subordinate = User.objects.create_user(
            username="tracking_subordinate",
            password="StrongPass123!",
            role=self.employee_role,
            manager=self.lead,
        )

    def test_employee_can_create_and_list_own_entries(self):
        self.client.force_authenticate(user=self.employee)
        create_response = self.client.post(
            "/api/v1/tracking/my/",
            {
                "project_name": "Backend",
                "task_name": "Implement tracking",
                "work_date": "2026-03-11",
                "duration_seconds": 3600,
                "source": "manual",
            },
            format="json",
        )
        self.assertEqual(create_response.status_code, 201)

        list_response = self.client.get("/api/v1/tracking/my/")
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(len(list_response.data["results"]), 1)
        self.assertEqual(list_response.data["summary"]["total_seconds"], 3600)

    def test_employee_can_delete_own_entry(self):
        entry = TimeEntry.objects.create(
            user=self.employee,
            project_name="Backend",
            task_name="Cleanup",
            work_date="2026-03-11",
            duration_seconds=900,
        )
        self.client.force_authenticate(user=self.employee)
        response = self.client.delete(f"/api/v1/tracking/my/{entry.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(TimeEntry.objects.filter(id=entry.id).exists())

    def test_teamlead_can_view_team_entries(self):
        entry = TimeEntry.objects.create(
            user=self.subordinate,
            project_name="Platform",
            task_name="Review",
            work_date="2026-03-11",
            duration_seconds=1200,
        )
        self.client.force_authenticate(user=self.lead)
        response = self.client.get("/api/v1/tracking/team/")
        self.assertEqual(response.status_code, 200)
        returned_ids = [item["id"] for item in response.data]
        self.assertEqual(returned_ids, [entry.id])
