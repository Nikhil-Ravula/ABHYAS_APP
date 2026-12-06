"""Local development settings for ABHYAS backend."""
import os

from .base import *  # noqa: F401, F403
from .base import _csv_env

DEBUG = os.environ.get('DJANGO_DEBUG', 'True').strip().lower() in ('1', 'true', 'yes')

if not SECRET_KEY:  # noqa: F405
    # Development-only ephemeral fallback so local startup works without secrets in Git.
    SECRET_KEY = 'dev-only-insecure-key-do-not-use-in-production'

ALLOWED_HOSTS = _csv_env('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1,10.0.2.2')

ENABLE_API_DOCS = True

# Allow DRF browsable API locally for easier developer inspection
REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES'] = (  # noqa: F405
    'rest_framework.renderers.JSONRenderer',
    'rest_framework.renderers.BrowsableAPIRenderer',
)

