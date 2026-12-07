from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from journal.models import JournalLog
from journal.permissions import IsJournalOwner
from journal.serializers import JournalLogSerializer
from koleksi.models import Tanaman


@api_view(["GET", "HEAD"])
@authentication_classes([SessionAuthentication])
@permission_classes([AllowAny])
def journal_choices(request):
    """Mengembalikan pilihan aktivitas dan status kesehatan untuk catatan jurnal."""
    return Response(
        {
            "activities": [
                {"value": value, "label": label}
                for value, label in JournalLog.Activity.choices
            ],
            "health_statuses": [
                {"value": value, "label": label}
                for value, label in JournalLog.HealthStatus.choices
            ],
        }
    )


@api_view(["GET", "HEAD", "POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsJournalOwner])
def journal_list(request):
    """Daftar catatan jurnal milik pengguna login dan tambah catatan baru."""
    if request.method in ("GET", "HEAD"):
        logs_qs = JournalLog.objects.filter(owner=request.user).select_related(
            "owner", "plant"
        )

        plant_param = (
            request.query_params.get("plant")
            or request.query_params.get("plant_id")
            or ""
        ).strip()
        if plant_param:
            if plant_param.isdigit() and len(plant_param) <= 18:
                tanaman = Tanaman.objects.filter(
                    pk=int(plant_param), pemilik=request.user
                ).first()
                if tanaman is not None:
                    logs_qs = logs_qs.filter(
                        Q(plant=tanaman)
                        | Q(plant__isnull=True, plant_name=tanaman.nama_panggilan)
                    )
                else:
                    logs_qs = logs_qs.none()
            else:
                logs_qs = logs_qs.none()

        activity = request.query_params.get("activity", "").strip()
        if activity:
            logs_qs = logs_qs.filter(activity=activity)

        health_status = request.query_params.get("health_status", "").strip()
        if health_status:
            logs_qs = logs_qs.filter(health_status=health_status)

        q = request.query_params.get("q", "").strip()
        if q:
            logs_qs = logs_qs.filter(
                Q(plant_name__icontains=q)
                | Q(plant_species__icontains=q)
                | Q(plant_type__icontains=q)
                | Q(fertilizer_type__icontains=q)
                | Q(health_tags__icontains=q)
                | Q(notes__icontains=q)
            )

        serializer = JournalLogSerializer(
            logs_qs, many=True, context={"request": request}
        )
        return Response(serializer.data)

    serializer = JournalLogSerializer(
        data=request.data, context={"request": request}
    )
    serializer.is_valid(raise_exception=True)
    serializer.save(owner=request.user)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "HEAD", "PUT", "PATCH", "DELETE"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsJournalOwner])
def journal_detail(request, log_id):
    """Detail, ubah, dan hapus satu catatan jurnal milik pengguna login."""
    log = get_object_or_404(
        JournalLog.objects.select_related("owner", "plant"), pk=log_id
    )
    permission = IsJournalOwner()
    if not permission.has_object_permission(request, journal_detail, log):
        raise PermissionDenied(detail=permission.message)

    if request.method in ("GET", "HEAD"):
        serializer = JournalLogSerializer(log, context={"request": request})
        return Response(serializer.data)

    if request.method == "DELETE":
        photo_name = log.photo.name if log.photo else ""
        photo_storage = log.photo.storage if log.photo else None
        log.delete()
        if photo_name and photo_storage:
            photo_storage.delete(photo_name)
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = JournalLogSerializer(
        log,
        data=request.data,
        partial=request.method == "PATCH",
        context={"request": request},
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)
