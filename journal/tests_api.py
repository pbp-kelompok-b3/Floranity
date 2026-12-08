from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APITestCase

from journal.models import JournalLog
from journal.permissions import IsJournalOwner
from koleksi.models import Tanaman


def uploaded_photo(name="journal.png", image_format="PNG", content_type="image/png"):
    output = BytesIO()
    Image.new("RGB", (40, 40), "#14532d").save(output, format=image_format)
    return SimpleUploadedFile(name, output.getvalue(), content_type=content_type)


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"]
)
class JournalAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(
            username="journal-owner", password="test-password"
        )
        self.other_user = User.objects.create_user(
            username="journal-other", password="test-password"
        )
        self.inactive_user = User.objects.create_user(
            username="journal-inactive", password="test-password", is_active=False
        )

        self.media = TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        self.owner_plant = Tanaman.objects.create(
            pemilik=self.owner,
            nama_panggilan="Monstera Ruang Kerja",
            nama_ilmiah="Monstera deliciosa",
            lokasi="Meja Kerja",
        )
        self.other_plant = Tanaman.objects.create(
            pemilik=self.other_user,
            nama_panggilan="Tanaman Rahasia Orang Lain",
            nama_ilmiah="Ficus lyrata",
            lokasi="Balkon Lain",
        )
        self.sample_plant = Tanaman.objects.create(
            pemilik=None,
            nama_panggilan="Tanaman Contoh Publik",
            nama_ilmiah="Sansevieria trifasciata",
        )

        self.now = timezone.now()
        self.owner_log = JournalLog.objects.create(
            owner=self.owner,
            plant=self.owner_plant,
            occurred_at=self.now - timedelta(hours=2),
            plant_name=self.owner_plant.nama_panggilan,
            plant_species=self.owner_plant.nama_ilmiah,
            plant_type="Indoor",
            activity=JournalLog.Activity.WATERING,
            water_volume_ml=Decimal("250.00"),
            health_status=JournalLog.HealthStatus.HEALTHY,
            health_tags="daun segar",
            notes="Disiram pagi hari",
        )
        self.other_log = JournalLog.objects.create(
            owner=self.other_user,
            plant=self.other_plant,
            occurred_at=self.now - timedelta(hours=1),
            plant_name=self.other_plant.nama_panggilan,
            plant_species=self.other_plant.nama_ilmiah,
            activity=JournalLog.Activity.FERTILIZING,
            notes="Catatan pribadi user lain",
        )

        self.choices_url = reverse("journal_api:journal-choices")
        self.list_url = reverse("journal_api:journal-list")
        self.owner_detail_url = reverse(
            "journal_api:journal-detail", args=[self.owner_log.id]
        )
        self.other_detail_url = reverse(
            "journal_api:journal-detail", args=[self.other_log.id]
        )
        self.payload = {
            "occurred_at": self.now.isoformat(),
            "plant_name": "Basil Dapur",
            "plant_species": "Ocimum basilicum",
            "plant_type": "Herb",
            "activity": JournalLog.Activity.PRUNING,
            "health_status": JournalLog.HealthStatus.HEALTHY,
            "notes": "Pemangkasan pucuk",
        }

    def test_choices_endpoint_is_public_and_read_only(self):
        response = self.client.get(self.choices_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("activities", response.data)
        self.assertIn("health_statuses", response.data)
        self.assertEqual(
            self.client.head(self.choices_url).status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.client.post(self.choices_url, {}, format="json").status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def test_guest_cannot_access_journal_endpoints(self):
        self.assertEqual(
            self.client.get(self.list_url).status_code, status.HTTP_401_UNAUTHORIZED
        )
        self.assertEqual(
            self.client.post(self.list_url, self.payload, format="json").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        for method in ("get", "head", "put", "patch", "delete"):
            kwargs = {"format": "json"} if method in ("put", "patch") else {}
            data = (self.payload,) if method in ("put", "patch") else ()
            response = getattr(self.client, method)(
                self.owner_detail_url, *data, **kwargs
            )
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_collection_token_can_manage_journal_for_owned_plant(self):
        client = APIClient(enforce_csrf_checks=True)
        token = Token.objects.create(user=self.owner)
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        collection = client.get(reverse("koleksi_api:tanaman-list"))
        self.assertEqual(collection.status_code, status.HTTP_200_OK)
        self.assertEqual([plant["id"] for plant in collection.data], [self.owner_plant.pk])
        self.assertEqual(collection.data[0]["jumlah_log_perawatan"], 1)
        scoped = client.get(self.list_url, {"plant": self.owner_plant.pk})
        self.assertEqual(scoped.status_code, status.HTTP_200_OK)
        self.assertEqual([item["id"] for item in scoped.data], [str(self.owner_log.pk)])
        self.assertEqual(
            client.get(self.other_detail_url).status_code, status.HTTP_403_FORBIDDEN
        )

        created = client.post(
            self.list_url, {**self.payload, "plant": self.owner_plant.pk}, format="json"
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["plant"], self.owner_plant.pk)
        collection = client.get(reverse("koleksi_api:tanaman-list"))
        self.assertEqual(collection.data[0]["jumlah_log_perawatan"], 2)
        detail = reverse("journal_api:journal-detail", args=[created.data["id"]])
        self.assertEqual(
            client.patch(detail, {"notes": "Updated"}, format="json").status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(client.delete(detail).status_code, status.HTTP_204_NO_CONTENT)

    def test_inactive_user_cannot_access_journal_endpoints(self):
        self.client.force_authenticate(user=self.inactive_user)
        self.assertEqual(
            self.client.get(self.list_url).status_code, status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(
            self.client.post(self.list_url, self.payload, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get(self.owner_detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_owner_lists_only_own_logs_and_can_filter(self):
        self.client.force_authenticate(user=self.owner)
        second = JournalLog.objects.create(
            owner=self.owner,
            occurred_at=self.now,
            plant_name="Basil Dapur",
            plant_species="Ocimum basilicum",
            activity=JournalLog.Activity.GROWTH,
            health_status=JournalLog.HealthStatus.RECOVERING,
            notes="Tunas baru muncul",
        )

        res = self.client.get(self.list_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in res.data],
            [str(second.id), str(self.owner_log.id)],
        )

        by_plant = self.client.get(self.list_url, {"plant": self.owner_plant.id})
        self.assertEqual([item["id"] for item in by_plant.data], [str(self.owner_log.id)])

        by_other_plant = self.client.get(
            self.list_url, {"plant": self.other_plant.id}
        )
        self.assertEqual(by_other_plant.status_code, status.HTTP_200_OK)
        self.assertEqual(by_other_plant.data, [])

        by_activity = self.client.get(
            self.list_url, {"activity": JournalLog.Activity.GROWTH}
        )
        self.assertEqual([item["id"] for item in by_activity.data], [str(second.id)])

        by_search = self.client.get(self.list_url, {"q": "Tunas baru"})
        self.assertEqual([item["id"] for item in by_search.data], [str(second.id)])

    def test_other_user_cannot_access_or_modify_owner_log(self):
        self.client.force_authenticate(user=self.other_user)
        for method, body in [
            ("get", None),
            ("head", None),
            ("put", self.payload),
            ("patch", {"notes": "Dibajak"}),
            ("delete", None),
        ]:
            if body is None:
                res = getattr(self.client, method)(self.owner_detail_url)
            else:
                res = getattr(self.client, method)(
                    self.owner_detail_url, body, format="json"
                )
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
            if method != "head":
                self.assertEqual(res.data["detail"], IsJournalOwner.message)

        self.owner_log.refresh_from_db()
        self.assertEqual(self.owner_log.notes, "Disiram pagi hari")

    def test_owner_cannot_spoof_owner_or_weather_fields(self):
        self.client.force_authenticate(user=self.owner)
        res = self.client.post(
            self.list_url,
            {
                **self.payload,
                "owner": self.other_user.id,
                "weather_temperature_c": "33.50",
                "weather_humidity_percent": 80,
                "weather_rainfall_mm": "12.00",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        created = JournalLog.objects.get(pk=res.data["id"])
        self.assertEqual(created.owner, self.owner)
        self.assertIsNone(created.weather_temperature_c)
        self.assertIsNone(created.weather_humidity_percent)
        self.assertIsNone(created.weather_rainfall_mm)

    def test_owner_cannot_link_another_users_or_unowned_plant(self):
        self.client.force_authenticate(user=self.owner)
        for foreign_plant in (self.other_plant, self.sample_plant):
            res = self.client.post(
                self.list_url,
                {**self.payload, "plant": foreign_plant.id},
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("plant", res.data)

            patch_res = self.client.patch(
                self.owner_detail_url,
                {"plant": foreign_plant.id},
                format="json",
            )
            self.assertEqual(patch_res.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("plant", patch_res.data)

        self.owner_log.refresh_from_db()
        self.assertEqual(self.owner_log.plant_id, self.owner_plant.id)

    def test_browsable_api_scopes_plant_choices_to_current_user(self):
        self.client.force_authenticate(user=self.owner)
        res = self.client.get(self.list_url, HTTP_ACCEPT="text/html")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertContains(res, self.owner_plant.nama_panggilan)
        self.assertNotContains(res, self.other_plant.nama_panggilan)
        self.assertNotContains(res, self.sample_plant.nama_panggilan)

    def test_create_with_own_plant_autofills_plant_name_and_species(self):
        self.client.force_authenticate(user=self.owner)
        res = self.client.post(
            self.list_url,
            {
                "plant": self.owner_plant.id,
                "occurred_at": self.now.isoformat(),
                "activity": JournalLog.Activity.WATERING,
                "notes": "<b>Siram</b> pagi",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertEqual(res.data["plant_name"], self.owner_plant.nama_panggilan)
        self.assertEqual(res.data["plant_species"], self.owner_plant.nama_ilmiah)
        self.assertEqual(res.data["notes"], "Siram pagi")

    def test_validation_rejects_empty_plant_name_and_negative_water_volume(self):
        self.client.force_authenticate(user=self.owner)
        empty_res = self.client.post(
            self.list_url,
            {**self.payload, "plant_name": "<b> </b>"},
            format="json",
        )
        self.assertEqual(empty_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("plant_name", empty_res.data)

        neg_res = self.client.post(
            self.list_url,
            {**self.payload, "water_volume_ml": "-5.00"},
            format="json",
        )
        self.assertEqual(neg_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("water_volume_ml", neg_res.data)

    def test_owner_can_edit_via_put_and_patch(self):
        self.client.force_authenticate(user=self.owner)
        patch_res = self.client.patch(
            self.owner_detail_url,
            {"notes": "Diperbarui lewat PATCH", "water_volume_ml": "300.00"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK, patch_res.data)
        self.owner_log.refresh_from_db()
        self.assertEqual(self.owner_log.notes, "Diperbarui lewat PATCH")
        self.assertEqual(self.owner_log.water_volume_ml, Decimal("300.00"))

        put_res = self.client.put(
            self.owner_detail_url,
            self.payload,
            format="json",
        )
        self.assertEqual(put_res.status_code, status.HTTP_200_OK, put_res.data)
        self.owner_log.refresh_from_db()
        self.assertEqual(self.owner_log.plant_name, "Basil Dapur")
        self.assertEqual(self.owner_log.activity, JournalLog.Activity.PRUNING)

    def test_photo_allows_only_jpg_jpeg_webp_and_png(self):
        self.client.force_authenticate(user=self.owner)
        for filename, fmt, ctype in [
            ("photo.jpg", "JPEG", "image/jpeg"),
            ("photo.jpeg", "JPEG", "image/jpeg"),
            ("photo.webp", "WEBP", "image/webp"),
            ("photo.png", "PNG", "image/png"),
        ]:
            with self.subTest(filename=filename):
                res = self.client.post(
                    self.list_url,
                    {**self.payload, "photo": uploaded_photo(filename, fmt, ctype)},
                    format="multipart",
                )
                self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)

        gif_bytes = uploaded_photo("anim.gif", "GIF", "image/gif").read()
        invalid_uploads = [
            uploaded_photo("anim.gif", "GIF", "image/gif"),
            SimpleUploadedFile("diagram.svg", b"<svg></svg>", content_type="image/svg+xml"),
            SimpleUploadedFile("readme.txt", b"text", content_type="text/plain"),
            SimpleUploadedFile("fake.jpg", b"not-an-image", content_type="image/jpeg"),
            SimpleUploadedFile("disguised.webp", gif_bytes, content_type="image/webp"),
        ]
        for bad_file in invalid_uploads:
            with self.subTest(invalid_file=bad_file.name):
                res = self.client.patch(
                    self.owner_detail_url,
                    {"photo": bad_file},
                    format="multipart",
                )
                self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("photo", res.data)

    def test_owner_can_update_photo_and_delete_log(self):
        self.client.force_authenticate(user=self.owner)
        upload_res = self.client.patch(
            self.owner_detail_url,
            {"photo": uploaded_photo("first.png")},
            format="multipart",
        )
        self.assertEqual(upload_res.status_code, status.HTTP_200_OK, upload_res.data)
        self.owner_log.refresh_from_db()
        first_name = self.owner_log.photo.name
        storage = self.owner_log.photo.storage
        self.assertTrue(storage.exists(first_name))

        conflict_res = self.client.patch(
            self.owner_detail_url,
            {"photo": uploaded_photo("second.png"), "remove_photo": "true"},
            format="multipart",
        )
        self.assertEqual(conflict_res.status_code, status.HTTP_400_BAD_REQUEST)

        remove_res = self.client.patch(
            self.owner_detail_url,
            {"remove_photo": True},
            format="json",
        )
        self.assertEqual(remove_res.status_code, status.HTTP_200_OK)
        self.assertFalse(storage.exists(first_name))

        replace_res = self.client.patch(
            self.owner_detail_url,
            {"photo": uploaded_photo("third.jpg", "JPEG", "image/jpeg")},
            format="multipart",
        )
        self.assertEqual(replace_res.status_code, status.HTTP_200_OK)
        self.owner_log.refresh_from_db()
        third_name = self.owner_log.photo.name
        self.assertTrue(storage.exists(third_name))

        delete_res = self.client.delete(self.owner_detail_url)
        self.assertEqual(delete_res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(JournalLog.objects.filter(pk=self.owner_log.id).exists())
        self.assertFalse(storage.exists(third_name))

    def test_session_write_without_csrf_is_rejected_and_succeeds_with_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(
            client.login(username="journal-owner", password="test-password")
        )

        # Without CSRF token -> rejected
        self.assertEqual(
            client.post(self.list_url, self.payload, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            client.patch(
                self.owner_detail_url, {"notes": "Blocked"}, format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            client.delete(self.owner_detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # With CSRF token -> allowed
        csrf_res = client.get(reverse("akun_api:csrf"))
        token = csrf_res.data["csrfToken"]
        create_res = client.post(
            self.list_url,
            self.payload,
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
