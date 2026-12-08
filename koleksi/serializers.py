from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from django.utils.html import strip_tags
from rest_framework import serializers

from journal.models import JournalLog, plant_log_filter
from koleksi.models import JurnalPertumbuhan, Tanaman

_HTTP_URL_VALIDATOR = URLValidator(schemes=["http", "https"])


def _validate_foto_url(value):
    """Validasi URL atau path media foto tanaman/jurnal."""
    cleaned = strip_tags(value or "").strip()
    if not cleaned:
        return ""
    if cleaned.startswith("/media/"):
        return cleaned
    try:
        _HTTP_URL_VALIDATOR(cleaned)
    except DjangoValidationError as exc:
        raise serializers.ValidationError("URL foto tidak valid.") from exc
    return cleaned


class TanamanSerializer(serializers.ModelSerializer):
    """Serializer untuk data koleksi tanaman pribadi pengguna."""

    jumlah_jurnal = serializers.SerializerMethodField()
    jumlah_log_perawatan = serializers.SerializerMethodField()

    class Meta:
        model = Tanaman
        fields = [
            "id",
            "spesies_id",
            "nama_panggilan",
            "nama_ilmiah",
            "lokasi",
            "tanggal_mulai",
            "cahaya",
            "penyiraman",
            "tingkat_kesulitan",
            "foto",
            "catatan",
            "jumlah_jurnal",
            "jumlah_log_perawatan",
            "dibuat_pada",
            "diperbarui_pada",
        ]
        read_only_fields = ["id", "dibuat_pada", "diperbarui_pada"]

    def validate_nama_panggilan(self, value):
        value = strip_tags(value).strip()
        if not value:
            raise serializers.ValidationError("Nama panggilan tidak boleh kosong.")
        return value

    def validate_nama_ilmiah(self, value):
        return strip_tags(value).strip()

    def validate_lokasi(self, value):
        return strip_tags(value).strip()

    def validate_cahaya(self, value):
        return strip_tags(value).strip()

    def validate_penyiraman(self, value):
        return strip_tags(value).strip()

    def validate_tingkat_kesulitan(self, value):
        return strip_tags(value).strip()

    def validate_foto(self, value):
        return _validate_foto_url(value)

    def validate_catatan(self, value):
        return strip_tags(value)

    def get_jumlah_jurnal(self, obj):
        if hasattr(obj, "jumlah_jurnal_count"):
            return obj.jumlah_jurnal_count
        return obj.jurnals.count()

    def get_jumlah_log_perawatan(self, obj):
        if hasattr(obj, "jumlah_log_perawatan_count"):
            return obj.jumlah_log_perawatan_count or 0
        return JournalLog.objects.filter(
            plant_log_filter(obj.pk, obj.nama_panggilan), owner_id=obj.pemilik_id
        ).count()


class JurnalPertumbuhanSerializer(serializers.ModelSerializer):
    """Serializer untuk entri jurnal pertumbuhan suatu tanaman."""

    class Meta:
        model = JurnalPertumbuhan
        fields = [
            "id",
            "tanaman",
            "tanggal",
            "catatan",
            "foto",
            "dibuat_pada",
        ]
        read_only_fields = ["id", "tanaman", "dibuat_pada"]

    def validate_foto(self, value):
        return _validate_foto_url(value)

    def validate_catatan(self, value):
        return strip_tags(value)
