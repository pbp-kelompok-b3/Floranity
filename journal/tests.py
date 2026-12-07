from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from journal.forms import JournalLogForm
from journal.models import JournalLog
from koleksi.models import Tanaman
from koleksi.sample_data import SAMPLE_JOURNAL_LOG


def make_image_file(name, image_format, content_type):
    output = BytesIO()
    Image.new("RGB", (32, 32), "#2f5d3a").save(output, format=image_format)
    return SimpleUploadedFile(name, output.getvalue(), content_type=content_type)


class JournalLogTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username="garden-owner", password="test-pass")
        self.other_owner = User.objects.create_user(username="other-owner", password="test-pass")
        self.client.force_login(self.owner)

        self.media = TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

    def make_log(self, *, owner=None, plant=None, plant_name="Monstera meja belajar",
                 plant_species="Monstera deliciosa", occurred_at=None, notes="", photo=""):
        return JournalLog.objects.create(
            owner=owner or self.owner,
            plant=plant,
            occurred_at=occurred_at or timezone.now(),
            plant_name=plant_name,
            plant_species=plant_species,
            activity=JournalLog.Activity.WATERING,
            notes=notes,
            photo=photo,
        )

    def test_plant_detail_shows_only_matching_owners_entries_newest_first(self):
        now = timezone.now()
        older = self.make_log(occurred_at=now - timedelta(days=1), notes="Older entry")
        newer = self.make_log(occurred_at=now, notes="Newest entry")
        self.make_log(owner=self.other_owner, notes="Private entry")
        self.make_log(plant_name="Basil dapur", plant_species="Ocimum basilicum")

        response = self.client.get(reverse("koleksi:detail", args=[1]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["jurnal_list"]), [newer, older])
        self.assertContains(response, "Newest entry")
        self.assertNotContains(response, "Private entry")

    def test_plant_detail_uses_sample_journal_when_user_has_no_logs(self):
        response = self.client.get(reverse("koleksi:detail", args=[1]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["sample_log"], SAMPLE_JOURNAL_LOG)
        self.assertContains(response, "Contoh data")

    def test_journal_form_saves_entry_for_owner(self):
        form = JournalLogForm(data={
            "plant_name": "Monstera meja belajar",
            "plant_species": "Monstera deliciosa",
            "plant_type": "Indoor",
            "activity": JournalLog.Activity.WATERING,
            "occurred_at": "2026-10-28T10:30",
            "water_volume_ml": "250.00",
            "fertilizer_type": "",
            "health_status": JournalLog.HealthStatus.HEALTHY,
            "health_tags": "New leaves",
            "weather_temperature_c": "",
            "weather_humidity_percent": "",
            "weather_rainfall_mm": "",
            "notes": "Watered this morning",
        })

        self.assertTrue(form.is_valid(), form.errors)
        log = form.save_for_owner(self.owner)

        self.assertEqual(log.owner, self.owner)
        self.assertEqual(log.water_volume_ml, Decimal("250.00"))
        self.assertEqual(log.notes, "Watered this morning")

    def test_journal_form_allows_only_jpg_jpeg_webp_and_png_photos(self):
        base_data = {
            "plant_name": "Monstera meja belajar",
            "plant_species": "Monstera deliciosa",
            "plant_type": "Indoor",
            "activity": JournalLog.Activity.WATERING,
            "occurred_at": "2026-10-28T10:30",
            "health_status": JournalLog.HealthStatus.HEALTHY,
            "notes": "Cek foto",
        }
        valid_files = [
            make_image_file("leaf.jpg", "JPEG", "image/jpeg"),
            make_image_file("leaf.jpeg", "JPEG", "image/jpeg"),
            make_image_file("leaf.png", "PNG", "image/png"),
            make_image_file("leaf.webp", "WEBP", "image/webp"),
        ]
        for photo in valid_files:
            with self.subTest(filename=photo.name):
                form = JournalLogForm(data=base_data, files={"photo": photo})
                self.assertTrue(form.is_valid(), form.errors)

        invalid_files = [
            make_image_file("anim.gif", "GIF", "image/gif"),
            SimpleUploadedFile("vector.svg", b"<svg></svg>", content_type="image/svg+xml"),
            SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain"),
            SimpleUploadedFile("fake.jpg", b"not actually a jpeg", content_type="image/jpeg"),
            SimpleUploadedFile("disguised.png", make_image_file("a.gif", "GIF", "image/gif").read(), content_type="image/png"),
        ]
        for photo in invalid_files:
            with self.subTest(invalid_filename=photo.name):
                form = JournalLogForm(data=base_data, files={"photo": photo})
                self.assertFalse(form.is_valid())
                self.assertIn("photo", form.errors)

    def test_owner_can_edit_journal_entry_via_web_and_preserves_plant(self):
        plant = Tanaman.objects.create(
            pemilik=self.owner,
            nama_panggilan="Monstera Studio",
            nama_ilmiah="Monstera deliciosa",
        )
        initial_photo = make_image_file("before.png", "PNG", "image/png")
        log = self.make_log(plant=plant, plant_name=plant.nama_panggilan, notes="Awal", photo=initial_photo)
        old_name = log.photo.name
        storage = log.photo.storage
        self.assertTrue(storage.exists(old_name))

        list_res = self.client.get(reverse("koleksi:jurnal"))
        edit_url = reverse("koleksi:jurnal_ubah", args=[log.pk])
        self.assertContains(list_res, edit_url)

        detail_res = self.client.get(reverse("koleksi:detail", args=[plant.pk]))
        self.assertContains(detail_res, edit_url)

        get_res = self.client.get(edit_url)
        self.assertEqual(get_res.status_code, 200)
        self.assertTemplateUsed(get_res, "journal/journal_log_form.html")
        self.assertContains(get_res, "Simpan perubahan")

        replacement_photo = make_image_file("after.webp", "WEBP", "image/webp")
        post_res = self.client.post(
            edit_url,
            {
                "plant_name": "Monstera Studio Baru",
                "plant_species": "Monstera deliciosa",
                "plant_type": "Indoor",
                "activity": JournalLog.Activity.PRUNING,
                "occurred_at": "2026-11-01T08:45",
                "water_volume_ml": "",
                "fertilizer_type": "",
                "health_status": JournalLog.HealthStatus.HEALTHY,
                "health_tags": "Tunas baru",
                "notes": "Setelah dipangkas",
                "photo": replacement_photo,
                "next": reverse("koleksi:detail", args=[plant.pk]),
            },
        )
        self.assertRedirects(post_res, reverse("koleksi:detail", args=[plant.pk]))

        log.refresh_from_db()
        self.assertEqual(log.plant_id, plant.pk)
        self.assertEqual(log.plant_name, "Monstera Studio Baru")
        self.assertEqual(log.activity, JournalLog.Activity.PRUNING)
        self.assertEqual(log.notes, "Setelah dipangkas")
        self.assertFalse(storage.exists(old_name))
        self.assertTrue(storage.exists(log.photo.name))

    def test_edit_journal_blocks_other_users_anonymous_and_open_redirect(self):
        log = self.make_log(notes="Catatan rahasia")
        edit_url = reverse("koleksi:jurnal_ubah", args=[log.pk])

        # Open redirect via external next is ignored
        res_redirect = self.client.post(
            edit_url,
            {
                "plant_name": "Monstera meja belajar",
                "plant_species": "Monstera deliciosa",
                "activity": JournalLog.Activity.WATERING,
                "occurred_at": "2026-11-01T09:00",
                "health_status": JournalLog.HealthStatus.UNKNOWN,
                "notes": "Aman",
                "next": "https://evil.example.com/phish",
            },
        )
        self.assertRedirects(res_redirect, reverse("koleksi:jurnal"))

        # Other user cannot view or edit
        self.client.force_login(self.other_owner)
        self.assertEqual(self.client.get(edit_url).status_code, 403)
        self.assertEqual(
            self.client.post(edit_url, {"plant_name": "Hack", "activity": "other", "occurred_at": "2026-11-01T09:00"}).status_code,
            403,
        )
        log.refresh_from_db()
        self.assertEqual(log.notes, "Aman")

        # Anonymous user is redirected to login
        self.client.logout()
        self.assertEqual(self.client.get(edit_url).status_code, 302)
