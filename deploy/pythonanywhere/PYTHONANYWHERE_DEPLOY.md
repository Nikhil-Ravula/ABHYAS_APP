# Deploying ABHYAS Backend on PythonAnywhere (Free Plan)

## Free Plan Compatibility Summary
- **Python:** 3.12 or 3.13 (supported on PythonAnywhere `innit` / `haggis` system images).
- **Database:** Persistent SQLite stored outside the code directory (`~/abhyas_data/db.sqlite3`) with WAL mode enabled.
- **Cloudinary:** `cloudinary.com` is on PythonAnywhere's Free allowlist; outbound requests route through `http://proxy.server:3128` (`HTTP_PROXY`/`HTTPS_PROXY`), which `cloudinary_service.py` picks up automatically.
- **Disk & CPU:** 512 MiB disk / 100 CPU sec/day. PDFs are stored on Cloudinary and downloaded directly by Flutter from Cloudinary CDN, keeping PythonAnywhere CPU and disk usage minimal.

---

## Step-by-Step Deployment (Run in PythonAnywhere Bash Console)

1. **Upload or clone the `backend/` folder** (for example into `~/ABHYAS-ANDROID/backend`).

2. **Create a Python 3.12/3.13 virtual environment and install dependencies:**
   ```bash
   mkvirtualenv abhyas --python=/usr/bin/python3.12
   cd ~/ABHYAS-ANDROID/backend
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

3. **Create persistent data directory & production `.env`:**
   ```bash
   mkdir -p ~/abhyas_data
   cp deploy/pythonanywhere/.env.pythonanywhere.example .env
   chmod 600 .env
   python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```
   Edit `.env` (`nano .env`) and fill in:
   - `DJANGO_SECRET_KEY` (paste the generated 50+ char key)
   - `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` *(rotate your secret in Cloudinary Console before production)*

4. **Verify production settings & initialize database:**
   ```bash
   DJANGO_ENV=production DJANGO_SETTINGS_MODULE=config.settings.production python manage.py check --deploy
   DJANGO_ENV=production DJANGO_SETTINGS_MODULE=config.settings.production python manage.py migrate
   DJANGO_ENV=production DJANGO_SETTINGS_MODULE=config.settings.production python manage.py seed_academics
   DJANGO_ENV=production DJANGO_SETTINGS_MODULE=config.settings.production python manage.py createsuperuser
   DJANGO_ENV=production DJANGO_SETTINGS_MODULE=config.settings.production python manage.py collectstatic --noinput
   ```

5. **Verify Cloudinary connectivity from PythonAnywhere:**
   ```bash
   DJANGO_ENV=production DJANGO_SETTINGS_MODULE=config.settings.production python manage.py test_cloudinary
   ```

6. **Configure PythonAnywhere Web Tab:**
   - **Source code:** `/home/abhyas/ABHYAS-ANDROID/backend`
   - **Virtualenv:** `/home/abhyas/.virtualenvs/abhyas`
   - **WSGI configuration file:** Replace contents with `deploy/pythonanywhere/wsgi_pythonanywhere.py.example` (adjusting `PROJECT_ROOT` if needed).
   - **Static files:** URL `/static/` → Directory `/home/abhyas/ABHYAS-ANDROID/backend/staticfiles`
   - **Security:** Enable **Force HTTPS** toggle.
   - Click **Reload `abhyas.pythonanywhere.com`**.

7. **Verify Production Endpoints:**
   ```bash
   curl -i https://abhyas.pythonanywhere.com/api/v1/health/
   ```
   Expected: `HTTP/2 200` with `{"success":true,"service":"abhyas-backend","version":"v1","database":"ok"}`.

