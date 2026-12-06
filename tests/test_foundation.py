"""Phase 3 foundation tests: startup, health check, API schema, and production guards."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings
from rest_framework import status


class HealthCheckTests(TestCase):
    def test_health_endpoint_returns_ok(self):
        response = self.client.get('/api/v1/health/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = response.json()
        self.assertTrue(payload['success'])
        self.assertEqual(payload['service'], 'abhyas-backend')
        self.assertEqual(payload['version'], 'v1')
        self.assertEqual(payload['database'], 'ok')

    def test_openapi_schema_accessible_in_local_mode(self):
        response = self.client.get('/api/v1/schema/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_landing_page_renders_with_download_link(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            releases_dir = Path(tmp_dir)
            (releases_dir / 'version.json').write_text('{"version": "1.0.3"}', encoding='utf-8')
            (releases_dir / 'abhyas-latest.apk').write_bytes(b'PK\x03\x04' + b'\x00' * 1024)
            with override_settings(APP_RELEASES_DIR=releases_dir):
                response = self.client.get('/')
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                html = response.content.decode('utf-8')
                self.assertIn('ABHYAS', html)
                self.assertIn('v1.0.3', html)
                self.assertIn('/api/v1/app/latest.apk', html)


class ProductionSettingsSecurityTests(TestCase):
    def test_production_rejects_missing_secret_key(self):
        backend_dir = Path(settings.BASE_DIR)
        env = os.environ.copy()
        env['DJANGO_SETTINGS_MODULE'] = 'config.settings.production'
        env['DJANGO_SECRET_KEY'] = ''
        env['DJANGO_ALLOWED_HOSTS'] = 'abhyas.pythonanywhere.com'
        proc = subprocess.run(
            [sys.executable, '-c', 'import django; django.setup()'],
            cwd=str(backend_dir),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('DJANGO_SECRET_KEY', proc.stderr)

    def test_production_rejects_missing_allowed_hosts(self):
        backend_dir = Path(settings.BASE_DIR)
        env = os.environ.copy()
        env['DJANGO_SETTINGS_MODULE'] = 'config.settings.production'
        env['DJANGO_SECRET_KEY'] = 'a-strong-random-test-secret-key-not-for-prod-123456'
        env['DJANGO_ALLOWED_HOSTS'] = ''
        proc = subprocess.run(
            [sys.executable, '-c', 'import django; django.setup()'],
            cwd=str(backend_dir),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('DJANGO_ALLOWED_HOSTS', proc.stderr)

    def test_production_wsgi_boots_with_valid_env(self):
        backend_dir = Path(settings.BASE_DIR)
        env = os.environ.copy()
        env['DJANGO_ENV'] = 'production'
        env['DJANGO_SETTINGS_MODULE'] = 'config.settings.production'
        env['DJANGO_SECRET_KEY'] = 'a-strong-random-test-secret-key-not-for-prod-123456'
        env['DJANGO_ALLOWED_HOSTS'] = 'abhyas.pythonanywhere.com'
        proc = subprocess.run(
            [sys.executable, '-c', 'from config.wsgi import application; assert application is not None'],
            cwd=str(backend_dir),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)

