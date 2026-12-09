"""URL configuration for config project."""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from main import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/akun/', include('akun.api_urls')),
    path('api/v1/schedule/', include('schedule.api_urls')),
    path('api/v1/journal/', include('journal.api_urls')),
    path('api/v1/', include('koleksi.api_urls')),
    path('api-auth/', include('rest_framework.urls')),
    path('api/v1/', include('forum.api_endpoints')),
    path('', include('akun.urls')),
    path('', views.show_landing_page, name='home'),
    path('', include('koleksi.urls')),
    path('', include('forum.urls')),
    path('', include('schedule.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
