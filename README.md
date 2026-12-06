# ABHYAS Django REST Backend

Modular Django + DRF backend for the ABHYAS Android application.

## Structure

- `config/` — Django project configuration, split settings (`base`, `local`, `production`), ASGI/WSGI, and versioned URL routing (`/api/v1/`).
- `apps/core/` — Shared pagination, exception formatting, SQLite WAL setup, and `/api/v1/health/`.
- `apps/accounts/` — Independent user authentication, JWT lifecycle, profile, and password management.
- `apps/academics/` — `Regulation`, `Branch`, and `Subject` catalog models & APIs.
- `apps/papers/` — Previous Year Question Papers (`Paper`) and Important Questions (`ImportantQuestion`).
- `apps/uploads/` — Cloudinary PDF/image validation & upload service + student submission review queue.
- `apps/bookmarks/` — User bookmarks.
- `tests/` — Automated API and security tests.

## Local Setup

1. Create and activate virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill in values (never commit `.env`).
3. Run checks and tests:
   ```powershell
   python manage.py check
   python manage.py test
   python manage.py runserver
   ```

