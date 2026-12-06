"""Core health-check and utility API views."""
import json
from pathlib import Path

from django.conf import settings
from django.db import connections
from django.db.utils import OperationalError
from django.http import FileResponse
from django.shortcuts import render
from django.urls import reverse
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AppInfo
from .permissions import IsSuperuser


class HealthCheckView(APIView):
    """Lightweight health check verifying database connectivity."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = []

    @extend_schema(
        summary='API Health Check',
        responses={200: {'type': 'object'}},
    )
    def get(self, request):
        db_ok = True
        try:
            with connections['default'].cursor() as cursor:
                cursor.execute('SELECT 1;')
                cursor.fetchone()
        except OperationalError:
            db_ok = False

        http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(
            {
                'success': db_ok,
                'service': 'abhyas-backend',
                'version': 'v1',
                'database': 'ok' if db_ok else 'unavailable',
            },
            status=http_status,
        )


class AppInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = AppInfo
        fields = (
            'about_us',
            'contact_us',
            'latest_version',
            'update_url',
            'force_update',
            'updated_at',
        )
        read_only_fields = ('updated_at',)

    def validate_latest_version(self, value: str) -> str:
        cleaned = (value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Latest version cannot be blank.')
        return cleaned

    def validate_update_url(self, value: str) -> str:
        cleaned = (value or '').strip()
        if cleaned and not cleaned.startswith('https://'):
            raise serializers.ValidationError('Update download URL must start with https://.')
        return cleaned


def _releases_dir() -> Path:
    return Path(getattr(settings, 'APP_RELEASES_DIR', settings.BASE_DIR / 'releases'))


def _read_release_manifest() -> dict:
    manifest_path = _releases_dir() / 'version.json'
    if not manifest_path.is_file():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


class AppInfoView(APIView):
    """Public read (for startup version check) or superuser update of AppInfo."""

    def get_permissions(self):
        if self.request.method in ('PATCH', 'PUT'):
            return [IsSuperuser()]
        return [permissions.AllowAny()]

    @extend_schema(responses={200: AppInfoSerializer})
    def get(self, request):
        info = AppInfo.get_solo()
        data = dict(AppInfoSerializer(info).data)

        manifest = _read_release_manifest()
        manifest_version = str(manifest.get('version') or '').strip()
        if manifest_version:
            data['latest_version'] = manifest_version
        if 'force_update' in manifest:
            data['force_update'] = bool(manifest['force_update'])

        apk_path = _releases_dir() / 'abhyas-latest.apk'
        if apk_path.is_file():
            download_url = request.build_absolute_uri(reverse('v1:app-latest-apk'))
            if download_url.startswith('http://') and not getattr(settings, 'DEBUG', False):
                download_url = 'https://' + download_url[len('http://'):]
            data['update_url'] = download_url

        return Response({'success': True, 'info': data})

    @extend_schema(request=AppInfoSerializer, responses={200: AppInfoSerializer})
    def patch(self, request):
        info = AppInfo.get_solo()
        serializer = AppInfoSerializer(info, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'success': True, 'info': serializer.data})

    @extend_schema(request=AppInfoSerializer, responses={200: AppInfoSerializer})
    def put(self, request):
        return self.patch(request)


class AppApkDownloadView(APIView):
    """Stream the latest hosted Android APK from backend/releases/abhyas-latest.apk."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = []

    @extend_schema(responses={200: {'type': 'string', 'format': 'binary'}})
    def get(self, request):
        apk_path = _releases_dir() / 'abhyas-latest.apk'
        if not apk_path.is_file():
            return Response(
                {
                    'success': False,
                    'error': {
                        'code': 'not_found',
                        'message': 'Latest APK release is not available on the server.',
                    },
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        manifest = _read_release_manifest()
        version = str(manifest.get('version') or 'latest').strip()
        safe_version = ''.join(ch for ch in version if ch.isalnum() or ch in '._-') or 'latest'

        response = FileResponse(
            apk_path.open('rb'),
            as_attachment=True,
            filename=f'ABHYAS-v{safe_version}.apk',
            content_type='application/vnd.android.package-archive',
        )
        response['Content-Length'] = str(apk_path.stat().st_size)
        return response


def landing_page(request):
    """Public web landing page introducing ABHYAS with direct APK download."""
    from apps.academics.models import Subject
    from apps.papers.models import ImportantQuestion, Paper

    manifest = _read_release_manifest()
    app_version = str(manifest.get('version') or '').strip() or '1.0.0'

    about_us = (
        'ABHYAS helps engineering students access Previous Year Question Papers '
        'and unit-wise Important Questions anytime — online and offline.'
    )
    contact_us = 'Reach out through the ABHYAS Android app for support and feedback.'
    papers_count = 0
    subjects_count = 0
    iq_count = 0

    try:
        info = AppInfo.get_solo()
        if info.about_us.strip():
            about_us = info.about_us.strip()
        if info.contact_us.strip():
            contact_us = info.contact_us.strip()
        if not manifest.get('version') and info.latest_version.strip():
            app_version = info.latest_version.strip()
        papers_count = Paper.objects.filter(is_active=True).count()
        subjects_count = Subject.objects.filter(is_active=True).count()
        iq_count = ImportantQuestion.objects.filter(is_active=True).count()
    except OperationalError:
        pass

    apk_path = _releases_dir() / 'abhyas-latest.apk'
    apk_available = apk_path.is_file()
    apk_size_mb = (
        f'{apk_path.stat().st_size / (1024 * 1024):.1f} MB'
        if apk_available
        else ''
    )

    return render(
        request,
        'index.html',
        {
            'app_version': app_version,
            'apk_available': apk_available,
            'apk_size_mb': apk_size_mb,
            'download_url': reverse('v1:app-latest-apk'),
            'about_us': about_us,
            'contact_us': contact_us,
            'papers_count': papers_count,
            'subjects_count': subjects_count,
            'iq_count': iq_count,
        },
    )

