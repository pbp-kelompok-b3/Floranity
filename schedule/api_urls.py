from django.urls import path

from . import api_views

app_name = "schedule_api"

urlpatterns = [
    path("", api_views.calendar, name="calendar"),
    path("synchronize/", api_views.synchronize_schedule, name="synchronize"),
    path("bulk-action/", api_views.bulk_action, name="bulk_action"),
]
