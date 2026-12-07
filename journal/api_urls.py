from django.urls import path

from journal import api_views

app_name = "journal_api"

urlpatterns = [
    path("", api_views.journal_list, name="journal-list"),
    path("choices/", api_views.journal_choices, name="journal-choices"),
    path("<uuid:log_id>/", api_views.journal_detail, name="journal-detail"),
]
