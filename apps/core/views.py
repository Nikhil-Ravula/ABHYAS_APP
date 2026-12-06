"""Core health-check and utility API views."""
from django.db import connections
from django.db.utils import OperationalError
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView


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

