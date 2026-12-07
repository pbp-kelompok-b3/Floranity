from django import forms

from .models import JournalLog
from .validators import validate_journal_photo

_UNSET = object()


class JournalLogForm(forms.ModelForm):

    SECTION_FIELDS = (
        ("Activity Details", ("plant_name", "plant_species", "plant_type", "activity", "occurred_at")),
        (
            "Plant Health & Care",
            (
                "water_volume_ml",
                "fertilizer_type",
                "health_status",
                "health_tags",
                "weather_temperature_c",
                "weather_humidity_percent",
                "weather_rainfall_mm",
            ),
        ),
        ("Photos & Notes", ("photo", "notes")),
    )

    class Meta:
        model = JournalLog
        fields = (
            "plant_name",
            "plant_species",
            "plant_type",
            "activity",
            "occurred_at",
            "water_volume_ml",
            "fertilizer_type",
            "health_status",
            "health_tags",
            "weather_temperature_c",
            "weather_humidity_percent",
            "weather_rainfall_mm",
            "photo",
            "notes",
        )
        widgets = {
            "occurred_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
            "health_tags": forms.TextInput(attrs={"placeholder": "e.g. new growth, yellow leaves"}),
            "notes": forms.Textarea(attrs={"rows": 4}),
            "weather_temperature_c": forms.NumberInput(attrs={"step": "0.01"}),
            "weather_humidity_percent": forms.NumberInput(attrs={"min": 0, "max": 100}),
            "weather_rainfall_mm": forms.NumberInput(attrs={"step": "0.01", "min": 0}),
            "photo": forms.ClearableFileInput(
                attrs={"accept": ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"}
            ),
        }
        help_texts = {
            "photo": "JPG, JPEG, PNG, atau WebP, maksimal 5 MB.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._initial_photo_name = (
            self.instance.photo.name
            if self.instance and self.instance.pk and self.instance.photo
            else ""
        )
        self._initial_photo_storage = (
            self.instance.photo.storage
            if self._initial_photo_name
            else None
        )
        for field_name in (
            "weather_temperature_c",
            "weather_humidity_percent",
            "weather_rainfall_mm",
        ):
            self.fields[field_name].disabled = True

    def clean_photo(self):
        return validate_journal_photo(self.cleaned_data.get("photo"))

    @property
    def sections(self):
        return [
            (title, [self[name] for name in field_names])
            for title, field_names in self.SECTION_FIELDS
        ]

    def save_for_owner(self, owner, plant=_UNSET, commit=True):
        instance = self.save(commit=False)
        instance.owner = owner
        if plant is not _UNSET:
            instance.plant = plant
        if commit:
            instance.save()
            self.save_m2m()
            if (
                self._initial_photo_name
                and self._initial_photo_storage
                and (not instance.photo or instance.photo.name != self._initial_photo_name)
            ):
                self._initial_photo_storage.delete(self._initial_photo_name)
        return instance
