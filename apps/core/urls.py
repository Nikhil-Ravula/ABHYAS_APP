"""URL routes for core endpoints."""
from django.urls import path
from .views import AppApkDownloadView, AppInfoView, HealthCheckView

urlpatterns = [
    path('health/', HealthCheckView.as_view(), name='health-check'),
    path('info/', AppInfoView.as_view(), name='app-info'),
    path('app/latest.apk', AppApkDownloadView.as_view(), name='app-latest-apk'),
]

