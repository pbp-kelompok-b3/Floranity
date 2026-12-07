import math
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from koleksi.decorators import rate_limit_sensitive

from .models import WateringSchedule
from .services import (
    HORIZON_DAYS, apply_schedule_action, owned_schedules, schedule_groups, synchronize,
)


@login_required
@require_GET
def calendar(request):
    city = request.session.get("schedule_city", "Jakarta")
    today = timezone.localdate()
    plant_options = list(
        request.user.koleksi_tanaman.only("id", "nama_panggilan").order_by("nama_panggilan")
    )
    allowed_days = {"1", "3", "7"}
    allowed_statuses = {"active", "planned", "completed", "dismissed", "all"}
    days = request.GET.get("days", "7")
    status = request.GET.get("status", "active")
    query = request.GET.get("q", "").strip()[:80]
    plant_id = request.GET.get("plant", "")

    if days not in allowed_days:
        days = "7"
    if status not in allowed_statuses:
        status = "active"
    if (
        not plant_id.isdigit()
        or len(plant_id) > 18
        or plant_id not in {str(plant.pk) for plant in plant_options}
    ):
        plant_id = ""

    entries = schedule_groups(
        request.user,
        days=int(days),
        status=status,
        plant_id=plant_id,
        search=query,
    )
    summary = owned_schedules(request.user).filter(
        scheduled_for__range=(today, today + timedelta(days=HORIZON_DAYS - 1)),
    ).aggregate(
        planned=Count("pk", filter=Q(status=WateringSchedule.Status.PLANNED)),
        completed=Count("pk", filter=Q(status=WateringSchedule.Status.COMPLETED)),
        dismissed=Count("pk", filter=Q(status=WateringSchedule.Status.DISMISSED)),
    )
    return render(request, "schedule/calendar.html", {
        "schedule_groups": entries,
        "city": city,
        "plant_options": plant_options,
        "filter_days": days,
        "filter_status": status,
        "filter_plant": int(plant_id) if plant_id else None,
        "filter_query": query,
        "has_filters": bool(query or plant_id or days != "7" or status != "active"),
        "latitude": request.session.get("schedule_latitude"),
        "longitude": request.session.get("schedule_longitude"),
        "has_coordinates": (
            request.session.get("schedule_latitude") is not None
            and request.session.get("schedule_longitude") is not None
        ),
        "horizon_days": HORIZON_DAYS,
        "today": today,
        "planned_count": summary["planned"],
        "completed_count": summary["completed"],
        "dismissed_count": summary["dismissed"],
        "weather_provider": request.session.get("schedule_weather_provider", "Belum disinkronkan"),
        "last_synced": request.session.get("schedule_last_synced", ""),
        "has_synced": bool(request.session.get("schedule_last_synced")),
        "has_plants": request.user.koleksi_tanaman.exists(),
    })


@login_required
@require_POST
@rate_limit_sensitive(max_requests=8, window_seconds=60, key_prefix="schedule")
def synchronize_schedule(request):
    city = request.POST.get("city", "").strip()
    if len(city) > 100 or any(ord(character) < 32 or ord(character) == 127 for character in city):
        messages.error(request, "Nama kota tidak valid. Masukkan kota hingga 100 karakter.")
        return redirect("schedule:calendar")

    raw_latitude = request.POST.get("latitude", "").strip()
    raw_longitude = request.POST.get("longitude", "").strip()
    latitude = longitude = None
    coordinate_error = None
    if bool(raw_latitude) != bool(raw_longitude):
        coordinate_error = "Data lokasi perangkat tidak lengkap."
    elif raw_latitude and raw_longitude:
        try:
            latitude = float(raw_latitude)
            longitude = float(raw_longitude)
        except ValueError:
            coordinate_error = "Koordinat lokasi tidak valid."
        if coordinate_error is None and (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            coordinate_error = "Koordinat lokasi berada di luar jangkauan yang valid."

    if coordinate_error:
        latitude = longitude = None
        if not city or city.casefold() == "lokasi saya":
            messages.error(request, f"{coordinate_error} Pilih lokasi lagi atau masukkan kota secara manual.")
            return redirect("schedule:calendar")
        messages.warning(request, f"{coordinate_error} Jadwal memakai kota yang dimasukkan.")

    if latitude is not None:
        city = city or "Lokasi saya"
    elif not city or city.casefold() == "lokasi saya":
        messages.error(request, "Masukkan kota atau pilih lokasi perangkat untuk memperbarui jadwal cuaca.")
        return redirect("schedule:calendar")

    request.session["schedule_city"] = city
    request.session["schedule_latitude"] = latitude
    request.session["schedule_longitude"] = longitude
    result = synchronize(request.user, city, latitude, longitude)
    request.session["schedule_weather_provider"] = result["provider"]
    request.session["schedule_last_synced"] = timezone.localtime(result["synced_at"]).strftime("%d/%m %H:%M")
    if not result["plant_count"]:
        messages.info(request, "Tambahkan tanaman ke koleksimu untuk membuat jadwal penyiraman.")
    elif result["weather_message"]:
        messages.warning(request, result["weather_message"])
        messages.success(request, f"{result['schedule_count']} pengingat diperbarui untuk {city}.")
    else:
        messages.success(request, f"{result['schedule_count']} pengingat diperbarui untuk {city}.")
    return redirect("schedule:calendar")


@login_required
@require_POST
@rate_limit_sensitive(max_requests=15, window_seconds=60, key_prefix="schedule")
def bulk_action(request):
    action = request.POST.get("action", "")
    raw_ids = request.POST.getlist("schedule_ids")
    single_complete = request.POST.get("single_complete", "")
    if single_complete:
        action = "complete"
        raw_ids = [single_complete]
    allowed_actions = {"complete", "dismiss", "restore"}
    if action not in allowed_actions:
        messages.error(request, "Pilih tindakan jadwal yang valid.")
        return redirect("schedule:calendar")

    if not raw_ids or len(raw_ids) > 100 or any(not value.isascii() or not value.isdecimal() or len(value) > 18 for value in raw_ids):
        messages.error(request, "Pilih maksimal 100 jadwal yang valid.")
        return redirect("schedule:calendar")

    schedule_ids = {int(value) for value in raw_ids}
    updated_count, future_count = apply_schedule_action(request.user, action, schedule_ids)

    if not updated_count and action == "complete" and future_count:
        messages.info(request, "Penyiraman hanya dapat dicatat pada atau setelah tanggal jadwal.")
    elif not updated_count:
        messages.info(request, "Tidak ada jadwal terpilih yang memenuhi tindakan tersebut.")
    elif action == "complete":
        messages.success(request, f"{updated_count} penyiraman dicatat di jurnal.")
        if future_count:
            messages.info(request, f"{future_count} jadwal mendatang tetap terjadwal hingga tanggalnya tiba.")
    elif action == "dismiss":
        messages.success(request, f"{updated_count} jadwal diarsipkan. Jadwal dapat dipulihkan melalui filter arsip.")
    else:
        messages.success(request, f"{updated_count} jadwal dipulihkan ke daftar aktif.")
    return redirect("schedule:calendar")
