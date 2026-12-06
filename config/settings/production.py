"""Production settings for ABHYAS backend (PythonAnywhere)."""
import os
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401, F403
from .base import _csv_env

DEBUG = False

if not SECRET_KEY or SECRET_KEY.startswith('replace-with-') or 'insecure' in SECRET_KEY:  # noqa: F405
    raise ImproperlyConfigured('A strong DJANGO_SECRET_KEY environment variable is required in production.')

ALLOWED_HOSTS = _csv_env('DJANGO_ALLOWED_HOSTS')
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured('DJANGO_ALLOWED_HOSTS environment variable is required in production.')

ENABLE_API_DOCS = os.environ.get('ENABLE_API_DOCS', 'False').strip().lower() in ('1', 'true', 'yes')

# HTTPS & Proxy Security (PythonAnywhere terminates TLS at reverse proxy)
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'True').strip().lower() in ('1', 'true', 'yes')
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_REFERRER_POLICY = 'same-origin'

