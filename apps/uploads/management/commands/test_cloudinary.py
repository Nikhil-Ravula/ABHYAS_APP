"""Live smoke test for Cloudinary PDF upload, public HTTPS delivery, and cleanup."""
import io
import os
import sys

import requests
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand
from reportlab.pdfgen import canvas

from apps.uploads.services import (
    CloudinaryConfigError,
    CloudinaryServiceError,
    delete_asset,
    is_cloudinary_configured,
    upload_pdf,
)


def _build_test_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    pdf.drawString(72, 720, 'ABHYAS Cloudinary Smoke Test PDF')
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


class Command(BaseCommand):
    help = 'Upload a small valid test PDF to Cloudinary, verify public HTTPS download, and delete it.'

    def handle(self, *args, **options):
        if not is_cloudinary_configured():
            self.stderr.write(
                self.style.ERROR(
                    'Cloudinary credentials are not configured in backend/.env. '
                    'Set CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET.'
                )
            )
            sys.exit(1)

        pdf_bytes = _build_test_pdf_bytes()
        test_file = SimpleUploadedFile('smoke_test.pdf', pdf_bytes, content_type='application/pdf')

        uploaded = None
        try:
            uploaded = upload_pdf(test_file, folder='abhyas/smoke_tests', check_duplicate=False)
            self.stdout.write(f'Uploaded test PDF: public_id={uploaded.public_id} size={uploaded.file_size}B')

            proxies = {}
            https_proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
            if https_proxy:
                proxies['https'] = https_proxy

            resp = requests.get(uploaded.secure_url, timeout=20, proxies=proxies or None)
            if resp.status_code != 200 or not resp.content.startswith(b'%PDF-'):
                self.stderr.write(
                    self.style.ERROR(
                        f'Public PDF retrieval failed (HTTP {resp.status_code}). '
                        'If HTTP 401/403/404 on a Free Cloudinary account, enable '
                        '"Allow delivery of PDF and ZIP files" in Cloudinary Console -> Settings -> Security.'
                    )
                )
                sys.exit(2)

            self.stdout.write(self.style.SUCCESS('Public HTTPS retrieval verified (%PDF- signature matched).'))
        except (CloudinaryConfigError, CloudinaryServiceError) as exc:
            self.stderr.write(self.style.ERROR(str(exc)))
            sys.exit(1)
        finally:
            if uploaded is not None:
                deleted = delete_asset(uploaded.public_id, resource_type=uploaded.resource_type)
                self.stdout.write(f'Cleanup test asset deleted={deleted}')

