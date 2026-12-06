"""Root URL configuration for ABHYAS backend with versioned API routing."""
import os
from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import landing_page

ADMIN_URL_PATH = os.environ.get('DJANGO_ADMIN_URL', 'admin/').lstrip('/')

api_v1_patterns = [
    path('', include('apps.core.urls')),
    path('auth/', include('apps.accounts.urls')),
    path('academics/', include('apps.academics.urls')),
    path('papers/', include('apps.papers.urls')),
    path('uploads/', include('apps.uploads.urls')),
    path('bookmarks/', include('apps.bookmarks.urls')),
]

if getattr(settings, 'ENABLE_API_DOCS', False):
    api_v1_patterns += [
        path('schema/', SpectacularAPIView.as_view(), name='api-schema'),
        path('docs/', SpectacularSwaggerView.as_view(url_name='api-schema'), name='api-docs'),
    ]

urlpatterns = [
    path('', landing_page, name='home'),
    path(ADMIN_URL_PATH, admin.site.urls),
    path('api/v1/', include((api_v1_patterns, 'v1'), namespace='v1')),
]

