from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APITestCase

from journal.models import JournalLog
from koleksi.models import Tanaman

from .models import WateringSchedule


class ScheduleAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.owner = User.objects.create_user(username="schedule-api-owner")
        self.other = User.objects.create_user(username="schedule-api-other")
        self.today = timezone.localdate()
        self.own_plant = Tanaman.objects.create(pemilik=self.owner, nama_panggilan="Fern")
        self.other_plant = Tanaman.objects.create(pemilik=self.other, nama_panggilan="Palm")
        self.own_entry = WateringSchedule.objects.create(
            owner=self.owner, plant=self.own_plant, scheduled_for=self.today
        )
        self.foreign_entry = WateringSchedule.objects.create(
            owner=self.other, plant=self.other_plant, scheduled_for=self.today
        )
        self.mismatched_entry = WateringSchedule.objects.create(
            owner=self.owner, plant=self.other_plant, scheduled_for=self.today + timedelta(days=1)
        )

    def authenticate_with_token(self):
        token = Token.objects.create(user=self.owner)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_all_endpoints_require_authentication(self):
        self.assertEqual(self.client.get(reverse("schedule_api:calendar")).status_code, 401)
        for endpoint in ("synchronize", "bulk_action"):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.client.post(reverse(f"schedule_api:{endpoint}")).status_code, 401)

    def test_calendar_scopes_schedule_and_plant_ownership(self):
        self.authenticate_with_token()
        url = reverse("schedule_api:calendar")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [entry["id"] for group in response.data["groups"] for entry in group["entries"]],
            [self.own_entry.pk],
        )
        self.assertEqual(self.client.get(url, {"plant": self.other_plant.pk}).data, {"groups": []})
        self.assertEqual(self.client.get(url, {"days": 99}).status_code, 400)

    def test_bulk_completion_skips_unauthorized_and_future_entries_and_is_repeatable(self):
        self.authenticate_with_token()
        future = WateringSchedule.objects.create(
            owner=self.owner, plant=self.own_plant, scheduled_for=self.today + timedelta(days=1)
        )
        payload = {
            "action": "complete",
            "schedule_ids": [self.own_entry.pk, future.pk, self.foreign_entry.pk, self.mismatched_entry.pk],
        }
        url = reverse("schedule_api:bulk_action")
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"updated_count": 1, "future_count": 1})
        self.assertEqual(self.client.post(url, payload, format="json").data["updated_count"], 0)
        for entry in (future, self.foreign_entry, self.mismatched_entry):
            entry.refresh_from_db()
            self.assertEqual(entry.status, WateringSchedule.Status.PLANNED)
        self.assertEqual(JournalLog.objects.count(), 1)
        self.assertEqual(JournalLog.objects.get().owner, self.owner)

    @patch("schedule.services.get_weather_forecast", return_value=({}, "Test", ""))
    def test_sync_validates_location_and_uses_authenticated_owner(self, forecast):
        self.authenticate_with_token()
        url = reverse("schedule_api:synchronize")
        self.assertEqual(self.client.post(url, {"latitude": 10}, format="json").status_code, 400)
        forecast.assert_not_called()
        response = self.client.post(url, {"city": "Depok", "owner": self.other.pk}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["plant_count"], 1)
        self.assertEqual(WateringSchedule.objects.filter(owner=self.other).count(), 1)

    def test_session_authentication_requires_csrf_for_writes(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(client.get(reverse("schedule_api:calendar")).status_code, 200)
        response = client.post(
            reverse("schedule_api:bulk_action"),
            {"action": "dismiss", "schedule_ids": [self.own_entry.pk]},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
