"""WSGI config for ABHYAS backend (PythonAnywhere compatible)."""
import os
from pathlib import Path

from dotenv import load_dotenv
from django.core.wsgi import get_wsgi_application

base_dir = Path(__file__).resolve().parent.parent
env_file = base_dir / '.env'
if env_file.exists():
    load_dotenv(env_file)

env_name = os.environ.get('DJANGO_ENV', 'local').strip().lower()
default_settings = (
    'config.settings.production'
    if env_name == 'production'
    else 'config.settings.local'
)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', default_settings)

application = get_wsgi_application()

