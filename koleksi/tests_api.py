from datetime import date

from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from koleksi.models import JurnalPertumbuhan, Tanaman


class KoleksiAPITest(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner", password="test-password"
        )
        self.other_user = User.objects.create_user(
            username="other", password="test-password"
        )
        self.tanaman = Tanaman.objects.create(
            pemilik=self.owner,
            nama_panggilan="Monstera Ruang Tamu",
            nama_ilmiah="Monstera deliciosa",
            lokasi="Ruang Tamu",
        )
        self.token_url = reverse("koleksi_api:api-token-auth")
        self.logout_url = reverse("koleksi_api:api-logout")
        self.katalog_list_url = reverse("koleksi_api:katalog-list")
        self.list_url = reverse("koleksi_api:tanaman-list")
        self.detail_url = reverse(
            "koleksi_api:tanaman-detail", args=[self.tanaman.id]
        )
        self.jurnal_url = reverse("koleksi_api:jurnal-list", args=[self.tanaman.id])
        self.payload = {
            "nama_panggilan": "Lidah Mertua",
            "nama_ilmiah": "Sansevieria trifasciata",
            "lokasi": "Balkon",
            "catatan": "Tahan kering",
        }

    def test_public_katalog_list(self):
        response = self.client.get(self.katalog_list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("results", response.data)

    def test_guest_cannot_access_koleksi(self):
        self.assertEqual(
            self.client.get(self.list_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.post(self.list_url, self.payload, format="json").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_token_login_access_and_logout(self):
        bad_res = self.client.post(
            self.token_url,
            {"username": "owner", "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

        token_res = self.client.post(
            self.token_url,
            {"username": "owner", "password": "test-password"},
            format="json",
        )
        self.assertEqual(token_res.status_code, status.HTTP_200_OK)
        token = token_res.data["token"]

        token_client = APIClient(enforce_csrf_checks=True)
        auth_header = f"Token {token}"
        list_res = token_client.get(self.list_url, HTTP_AUTHORIZATION=auth_header)
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_res.data), 1)

        create_res = token_client.post(
            self.list_url,
            self.payload,
            format="json",
            HTTP_AUTHORIZATION=auth_header,
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)

        logout_res = token_client.post(
            self.logout_url,
            {},
            format="json",
            HTTP_AUTHORIZATION=auth_header,
        )
        self.assertEqual(logout_res.status_code, status.HTTP_204_NO_CONTENT)

        revoked_res = token_client.get(self.list_url, HTTP_AUTHORIZATION=auth_header)
        self.assertEqual(revoked_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_can_list_create_and_search(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.tanaman.id)

        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Tanaman.objects.filter(pk=response.data["id"]).exists())

        search_res = self.client.get(self.list_url, {"q": "Lidah"})
        self.assertEqual(len(search_res.data), 1)

    def test_other_user_cannot_access_or_modify_tanaman(self):
        self.client.force_authenticate(user=self.other_user)
        self.assertEqual(
            self.client.get(self.detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                self.detail_url, {"nama_panggilan": "Hack"}, format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(self.detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_validation_rejects_empty_nama_panggilan(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.list_url,
            {**self.payload, "nama_panggilan": "   "},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("nama_panggilan", response.data)

    def test_patch_put_and_delete(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(
            self.detail_url, {"lokasi": "Teras"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.tanaman.refresh_from_db()
        self.assertEqual(self.tanaman.lokasi, "Teras")

        response = self.client.put(
            self.detail_url, self.payload, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Tanaman.objects.filter(pk=self.tanaman.id).exists())

    def test_jurnal_list_and_create(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.jurnal_url,
            {"tanggal": str(date.today()), "catatan": "Daun baru muncul"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(JurnalPertumbuhan.objects.count(), 1)

        list_res = self.client.get(self.jurnal_url)
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_res.data), 1)

    def test_session_write_without_csrf_is_rejected(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(
            client.login(username="owner", password="test-password")
        )
        response = client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_sorting_koleksi_by_urut(self):
        self.tanaman.tanggal_mulai = date(2026, 5, 1)
        self.tanaman.save()
        tanaman_awal = Tanaman.objects.create(
            pemilik=self.owner,
            nama_panggilan="Anggrek Bulan",
            tanggal_mulai=date(2026, 1, 10),
        )
        tanaman_baru = Tanaman.objects.create(
            pemilik=self.owner,
            nama_panggilan="Zamioculcas",
            tanggal_mulai=date(2026, 9, 15),
        )
        self.client.force_authenticate(user=self.owner)

        res_nama = self.client.get(self.list_url, {"urut": "nama"})
        self.assertEqual(
            [item["id"] for item in res_nama.data],
            [tanaman_awal.id, self.tanaman.id, tanaman_baru.id],
        )

        res_lama = self.client.get(self.list_url, {"urut": "lama"})
        self.assertEqual(
            [item["id"] for item in res_lama.data],
            [tanaman_awal.id, self.tanaman.id, tanaman_baru.id],
        )

        res_terbaru = self.client.get(self.list_url, {"urut": "terbaru"})
        self.assertEqual(
            [item["id"] for item in res_terbaru.data],
            [tanaman_baru.id, tanaman_awal.id, self.tanaman.id],
        )

    @override_settings(PERENUAL_API_KEY="")
    def test_create_with_spesies_id_autofills_care_guide(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.list_url,
            {
                "spesies_id": 1,
                "nama_panggilan": "Monstera Meja",
                "nama_ilmiah": "Monstera deliciosa",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["cahaya"], "Cahaya tidak langsung")
        self.assertEqual(response.data["penyiraman"], "Sedang")
        self.assertEqual(response.data["tingkat_kesulitan"], "Mudah")

    def test_foto_url_validation(self):
        self.client.force_authenticate(user=self.owner)
        bad_res = self.client.post(
            self.list_url,
            {**self.payload, "foto": "javascript:alert(1)"},
            format="json",
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("foto", bad_res.data)

        for valid_foto in [
            "",
            "/media/tanaman/a.jpg",
            "https://example.com/plant.jpg",
        ]:
            ok_res = self.client.post(
                self.list_url,
                {**self.payload, "foto": valid_foto},
                format="json",
            )
            self.assertEqual(ok_res.status_code, status.HTTP_201_CREATED)
            self.assertEqual(ok_res.data["foto"], valid_foto)

    def test_jurnal_detail_and_delete(self):
        jurnal = JurnalPertumbuhan.objects.create(
            tanaman=self.tanaman,
            tanggal=date.today(),
            catatan="Pemupukan awal",
        )
        jurnal_detail_url = reverse(
            "koleksi_api:jurnal-detail", args=[self.tanaman.id, jurnal.id]
        )

        self.client.force_authenticate(user=self.other_user)
        self.assertEqual(
            self.client.get(jurnal_detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(jurnal_detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.client.force_authenticate(user=self.owner)
        detail_res = self.client.get(jurnal_detail_url)
        self.assertEqual(detail_res.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_res.data["catatan"], "Pemupukan awal")

        delete_res = self.client.delete(jurnal_detail_url)
        self.assertEqual(delete_res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(JurnalPertumbuhan.objects.filter(pk=jurnal.id).exists())

    def test_list_query_count_avoids_n_plus_one(self):
        for i in range(5):
            tanaman = Tanaman.objects.create(
                pemilik=self.owner,
                nama_panggilan=f"Tanaman {i}",
            )
            JurnalPertumbuhan.objects.create(
                tanaman=tanaman,
                tanggal=date.today(),
                catatan=f"Catatan {i}",
            )

        self.client.force_authenticate(user=self.owner)
        with self.assertNumQueries(1):
            response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 6)
        counts = {item["nama_panggilan"]: item["jumlah_jurnal"] for item in response.data}
        self.assertEqual(counts["Monstera Ruang Tamu"], 0)
        self.assertEqual(counts["Tanaman 0"], 1)
