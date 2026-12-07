from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.html import strip_tags
from rest_framework import serializers

from journal.models import JournalLog
from journal.validators import validate_journal_photo
from koleksi.models import Tanaman


class OwnedPlantPrimaryKeyRelatedField(serializers.PrimaryKeyRelatedField):
    """Membatasi pilihan tanaman hanya pada koleksi milik pengguna aktif."""

    def get_queryset(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and user.is_authenticated and user.is_active:
            return Tanaman.objects.filter(pemilik=user)
        return Tanaman.objects.none()


class JournalLogSerializer(serializers.ModelSerializer):
    """Serializer untuk catatan jurnal perawatan dan pertumbuhan tanaman."""

    owner_username = serializers.CharField(source="owner.username", read_only=True)
    plant = OwnedPlantPrimaryKeyRelatedField(
        required=False,
        allow_null=True,
    )
    plant_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
    )
    activity_display = serializers.CharField(
        source="get_activity_display",
        read_only=True,
    )
    health_status_display = serializers.CharField(
        source="get_health_status_display",
        read_only=True,
    )
    remove_photo = serializers.BooleanField(
        write_only=True,
        required=False,
        default=False,
    )

    class Meta:
        model = JournalLog
        fields = [
            "id",
            "owner",
            "owner_username",
            "plant",
            "created_at",
            "occurred_at",
            "plant_name",
            "plant_species",
            "plant_type",
            "activity",
            "activity_display",
            "water_volume_ml",
            "fertilizer_type",
            "health_status",
            "health_status_display",
            "health_tags",
            "weather_temperature_c",
            "weather_humidity_percent",
            "weather_rainfall_mm",
            "notes",
            "photo",
            "remove_photo",
        ]
        read_only_fields = [
            "id",
            "owner",
            "owner_username",
            "created_at",
            "activity_display",
            "health_status_display",
            "weather_temperature_c",
            "weather_humidity_percent",
            "weather_rainfall_mm",
        ]
        extra_kwargs = {
            "photo": {"required": False, "allow_null": True},
        }

    def validate_plant(self, plant):
        if plant is not None:
            request = self.context.get("request")
            user = getattr(request, "user", None)
            if (
                not user
                or not user.is_authenticated
                or not user.is_active
                or plant.pemilik_id != user.id
            ):
                raise serializers.ValidationError(
                    "Anda tidak memiliki izin menautkan catatan ke tanaman ini."
                )
        return plant

    def validate_photo(self, value):
        if value is None:
            return value
        try:
            return validate_journal_photo(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)

    def validate_plant_name(self, value):
        return strip_tags(value).strip()

    def validate_plant_species(self, value):
        return strip_tags(value).strip()

    def validate_plant_type(self, value):
        return strip_tags(value).strip()

    def validate_fertilizer_type(self, value):
        return strip_tags(value).strip()

    def validate_health_tags(self, value):
        return strip_tags(value).strip()

    def validate_notes(self, value):
        return strip_tags(value)

    def validate_water_volume_ml(self, value):
        if value is not None and value < Decimal("0"):
            raise serializers.ValidationError(
                "Volume air tidak boleh bernilai negatif."
            )
        return value

    def validate(self, attrs):
        if attrs.get("remove_photo") and attrs.get("photo"):
            raise serializers.ValidationError(
                {"photo": ["Pilih unggah foto baru atau hapus foto, bukan keduanya."]}
            )

        effective_plant = attrs.get(
            "plant",
            getattr(self.instance, "plant", None),
        )
        plant_name_sent = (
            isinstance(self.initial_data, dict)
            and "plant_name" in self.initial_data
        )

        if self.instance is None or not self.partial:
            plant_name = attrs.get("plant_name", "")
            if not plant_name:
                if effective_plant is not None and not plant_name_sent:
                    attrs["plant_name"] = strip_tags(
                        effective_plant.nama_panggilan
                    ).strip()
                else:
                    raise serializers.ValidationError(
                        {"plant_name": ["Nama tanaman tidak boleh kosong."]}
                    )
            if (
                effective_plant is not None
                and "plant_species" not in attrs
                and self.instance is None
            ):
                attrs["plant_species"] = strip_tags(
                    effective_plant.nama_ilmiah
                ).strip()
        elif "plant_name" in attrs and not attrs["plant_name"]:
            raise serializers.ValidationError(
                {"plant_name": ["Nama tanaman tidak boleh kosong."]}
            )

        return attrs

    def create(self, validated_data):
        validated_data.pop("remove_photo", False)
        if validated_data.get("photo") is None:
            validated_data.pop("photo", None)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        remove_photo = validated_data.pop("remove_photo", False)
        new_photo = validated_data.get("photo", serializers.empty)
        old_name = instance.photo.name if instance.photo else ""
        old_storage = instance.photo.storage if instance.photo else None

        if remove_photo or new_photo is None:
            validated_data.pop("photo", None)
            instance.photo = ""

        updated = super().update(instance, validated_data)

        if old_name and old_storage:
            if remove_photo or new_photo is None or (
                new_photo is not serializers.empty and updated.photo.name != old_name
            ):
                old_storage.delete(old_name)

        return updated
