from rest_framework import serializers

from .models import WateringSchedule
from .services import HORIZON_DAYS


class ScheduleFiltersSerializer(serializers.Serializer):
    days = serializers.ChoiceField(choices=(1, 3, HORIZON_DAYS), default=HORIZON_DAYS)
    status = serializers.ChoiceField(
        choices=("active", "all", *WateringSchedule.Status.values), default="active"
    )
    plant = serializers.IntegerField(
        min_value=1, max_value=999_999_999_999_999_999, required=False
    )
    q = serializers.CharField(max_length=80, allow_blank=True, default="")


class ScheduleEntrySerializer(serializers.ModelSerializer):
    plant = serializers.IntegerField(source="plant_id", read_only=True)
    plant_name = serializers.CharField(source="plant.nama_panggilan", read_only=True)
    plant_species = serializers.CharField(source="plant.nama_ilmiah", read_only=True)

    class Meta:
        model = WateringSchedule
        fields = (
            "id", "plant", "plant_name", "plant_species", "scheduled_for", "status",
            "recommendation", "rainfall_mm", "temperature_max_c", "weather_source",
        )


class ScheduleGroupSerializer(serializers.Serializer):
    date = serializers.DateField()
    entries = ScheduleEntrySerializer(many=True)


class SynchronizationSerializer(serializers.Serializer):
    city = serializers.CharField(max_length=100, allow_blank=True, default="")
    latitude = serializers.FloatField(min_value=-90, max_value=90, required=False)
    longitude = serializers.FloatField(min_value=-180, max_value=180, required=False)

    def validate_city(self, city):
        if any(ord(character) < 32 or ord(character) == 127 for character in city):
            raise serializers.ValidationError("Nama kota tidak valid.")
        return city

    def validate(self, attrs):
        city = attrs["city"]
        latitude = attrs.get("latitude")
        longitude = attrs.get("longitude")
        if (latitude is None) != (longitude is None):
            raise serializers.ValidationError("Data lokasi perangkat tidak lengkap.")
        if latitude is not None:
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise serializers.ValidationError("Koordinat lokasi tidak valid.")
            attrs["city"] = city or "Lokasi saya"
        elif not city or city.casefold() == "lokasi saya":
            raise serializers.ValidationError({"city": "Masukkan kota atau pilih lokasi perangkat."})
        return attrs


class SynchronizationResultSerializer(serializers.Serializer):
    provider = serializers.CharField()
    weather_message = serializers.CharField()
    plant_count = serializers.IntegerField()
    schedule_count = serializers.IntegerField()
    synced_at = serializers.DateTimeField()


class BulkActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=("complete", "dismiss", "restore"))
    schedule_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=999_999_999_999_999_999),
        allow_empty=False,
        max_length=100,
    )
