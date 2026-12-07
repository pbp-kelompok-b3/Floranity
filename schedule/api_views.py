from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from .serializers import (
    BulkActionSerializer,
    ScheduleFiltersSerializer,
    ScheduleGroupSerializer,
    SynchronizationResultSerializer,
    SynchronizationSerializer,
)
from .services import apply_schedule_action, schedule_groups, synchronize


class SynchronizationThrottle(UserRateThrottle):
    scope = "schedule_sync"
    rate = "8/min"


class BulkActionThrottle(UserRateThrottle):
    scope = "schedule_bulk_action"
    rate = "15/min"


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def calendar(request):
    filters = ScheduleFiltersSerializer(data=request.query_params)
    filters.is_valid(raise_exception=True)
    params = filters.validated_data
    groups = schedule_groups(
        request.user,
        days=params["days"],
        status=params["status"],
        plant_id=params.get("plant"),
        search=params["q"],
    )
    return Response({"groups": ScheduleGroupSerializer(groups, many=True).data})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([SynchronizationThrottle])
def synchronize_schedule(request):
    serializer = SynchronizationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    result = synchronize(request.user, **serializer.validated_data)
    return Response(SynchronizationResultSerializer(result).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([BulkActionThrottle])
def bulk_action(request):
    serializer = BulkActionSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    params = serializer.validated_data
    updated_count, future_count = apply_schedule_action(
        request.user, params["action"], set(params["schedule_ids"])
    )
    return Response({"updated_count": updated_count, "future_count": future_count})
