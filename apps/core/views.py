"""Core health-check and utility API views."""
from django.db import connections
from django.db.utils import OperationalError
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
        fields = ('about_us', 'contact_us', 'updated_at')
        read_only_fields = ('updated_at',)


class AppInfoView(APIView):
    """Read (any authenticated user) or update (superuser) About Us & Contact Us content."""

    def get_permissions(self):
        if self.request.method in ('PATCH', 'PUT'):
            return [IsSuperuser()]
        return [permissions.IsAuthenticated()]

    @extend_schema(responses={200: AppInfoSerializer})
    def get(self, request):
        info = AppInfo.get_solo()
        return Response({'success': True, 'info': AppInfoSerializer(info).data})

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

