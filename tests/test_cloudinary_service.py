"""Phase 5 tests for content validators and Cloudinary upload/replace/delete service."""
import io
import os
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from apps.academics.models import Regulation, Subject
from apps.papers.models import Paper
from apps.uploads.services import (
    CloudinaryConfigError,
    configure_cloudinary,
    delete_paper_with_asset,
    is_cloudinary_configured,
    replace_paper_file,
    sanitize_filename,
    upload_iq_attachment,
    upload_pdf,
    validate_image_file,
    validate_pdf_file,
)


def make_valid_pdf_bytes(marker: bytes = b'test') -> bytes:
    return (
        b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%'
        + marker
        + b'\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n'
    )


def make_valid_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new('RGB', (16, 16), color=(108, 99, 255))
    img.save(buf, format='PNG')
    return buf.getvalue()


class FileValidatorTests(TestCase):
    def test_sanitize_filename_prevents_traversal(self):
        self.assertEqual(sanitize_filename('../../etc/passwd.pdf'), 'passwd.pdf')
        self.assertEqual(sanitize_filename('my "weird" file?.pdf'), 'my_weird_file_.pdf')

    def test_valid_pdf_passes_and_preserves_stream_position(self):
        data = make_valid_pdf_bytes(b'valid1')
        f = SimpleUploadedFile('notes.pdf', data, content_type='application/pdf')
        res = validate_pdf_file(f)
        self.assertEqual(res.extension, 'pdf')
        self.assertEqual(res.file_size, len(data))
        self.assertEqual(len(res.sha256_checksum), 64)
        self.assertEqual(f.read(), data)

    def test_rejects_fake_pdf_with_html_payload(self):
        fake = SimpleUploadedFile('evil.pdf', b'<html><script>alert(1)</script></html>', content_type='application/pdf')
        with self.assertRaises(ValidationError):
            validate_pdf_file(fake)

    def test_rejects_truncated_pdf_missing_eof(self):
        trunc = SimpleUploadedFile('trunc.pdf', b'%PDF-1.4\n1 0 obj\n', content_type='application/pdf')
        with self.assertRaises(ValidationError):
            validate_pdf_file(trunc)

    def test_rejects_wrong_extension_even_with_pdf_bytes(self):
        wrong_ext = SimpleUploadedFile('paper.exe', make_valid_pdf_bytes(), content_type='application/octet-stream')
        with self.assertRaises(ValidationError):
            validate_pdf_file(wrong_ext)

    @override_settings(MAX_PDF_UPLOAD_BYTES=32)
    def test_rejects_oversized_pdf(self):
        oversized = SimpleUploadedFile('big.pdf', make_valid_pdf_bytes(b'x' * 50), content_type='application/pdf')
        with self.assertRaises(ValidationError):
            validate_pdf_file(oversized)

    def test_valid_and_invalid_image_validation(self):
        valid_png = SimpleUploadedFile('diagram.png', make_valid_png_bytes(), content_type='image/png')
        res = validate_image_file(valid_png)
        self.assertEqual(res.file_format, 'png')
        self.assertEqual(res.resource_type, 'image')

        fake_png = SimpleUploadedFile('fake.png', b'%PDF-1.4\n%%EOF', content_type='image/png')
        with self.assertRaises(ValidationError):
            validate_image_file(fake_png)


class CloudinaryServiceTests(TestCase):
    def setUp(self):
        self.reg = Regulation.objects.create(code='R22')
        self.subject = Subject.objects.create(name='Operating Systems', code='CS402PC')

    @override_settings(
        CLOUDINARY_CLOUD_NAME='your-cloud-name',
        CLOUDINARY_API_KEY='your-api-key',
        CLOUDINARY_API_SECRET='your-api-secret',
    )
    def test_rejects_placeholder_credentials(self):
        self.assertFalse(is_cloudinary_configured())
        with self.assertRaises(CloudinaryConfigError):
            configure_cloudinary()

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch.dict(os.environ, {'HTTPS_PROXY': 'http://proxy.server:3128'})
    @patch('apps.uploads.services.cloudinary_service.cloudinary.utils.get_http_connector')
    @patch('apps.uploads.services.cloudinary_service.cloudinary.config')
    def test_configure_cloudinary_respects_proxy_env(self, mock_config, mock_connector):
        configure_cloudinary()
        mock_config.assert_called_once_with(
            cloud_name='demo-cloud',
            api_key='123456',
            api_secret='secret-value',
            secure=True,
            api_proxy='http://proxy.server:3128',
        )
        mock_connector.assert_called_once()

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.upload')
    def test_upload_pdf_and_duplicate_checksum_prevention(self, mock_upload):
        pdf_bytes = make_valid_pdf_bytes(b'unique-paper')
        mock_upload.return_value = {
            'public_id': 'abhyas/papers/abc123.pdf',
            'resource_type': 'raw',
            'secure_url': 'https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/papers/abc123.pdf',
            'bytes': len(pdf_bytes),
            'format': 'pdf',
        }

        f1 = SimpleUploadedFile('os_2024.pdf', pdf_bytes, content_type='application/pdf')
        result = upload_pdf(f1)
        self.assertEqual(result.public_id, 'abhyas/papers/abc123.pdf')
        self.assertEqual(result.resource_type, 'raw')
        self.assertTrue(result.secure_url.startswith('https://'))
        mock_upload.assert_called_once()

        Paper.objects.create(
            subject=self.subject,
            regulation=self.reg,
            year=2024,
            paper_type='regular',
            cloudinary_public_id=result.public_id,
            cloudinary_resource_type=result.resource_type,
            file_url=result.secure_url,
            original_filename=result.original_filename,
            file_size=result.file_size,
            file_format=result.file_format,
            sha256_checksum=result.sha256_checksum,
        )

        f_dup = SimpleUploadedFile('os_2024_copy.pdf', pdf_bytes, content_type='application/pdf')
        with self.assertRaises(ValidationError):
            upload_pdf(f_dup)

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.destroy')
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.upload')
    def test_replace_paper_file_cleans_up_old_asset_on_commit(self, mock_upload, mock_destroy):
        old_bytes = make_valid_pdf_bytes(b'old-version')
        paper = Paper.objects.create(
            subject=self.subject,
            regulation=self.reg,
            year=2024,
            paper_type='regular',
            cloudinary_public_id='abhyas/papers/old.pdf',
            cloudinary_resource_type='raw',
            file_url='https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/papers/old.pdf',
            file_size=len(old_bytes),
            sha256_checksum='a' * 64,
        )

        new_bytes = make_valid_pdf_bytes(b'new-version')
        mock_upload.return_value = {
            'public_id': 'abhyas/papers/new.pdf',
            'resource_type': 'raw',
            'secure_url': 'https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/papers/new.pdf',
            'bytes': len(new_bytes),
            'format': 'pdf',
        }
        mock_destroy.return_value = {'result': 'ok'}

        new_file = SimpleUploadedFile('os_new.pdf', new_bytes, content_type='application/pdf')
        with self.captureOnCommitCallbacks(execute=True):
            updated = replace_paper_file(paper, new_file)

        self.assertEqual(updated.cloudinary_public_id, 'abhyas/papers/new.pdf')
        mock_destroy.assert_called_once_with(
            'abhyas/papers/old.pdf',
            resource_type='raw',
            invalidate=True,
        )

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.destroy')
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.upload')
    def test_replace_paper_file_rolls_back_new_asset_on_db_failure(
        self, mock_upload, mock_destroy
    ):
        paper = Paper.objects.create(
            subject=self.subject,
            regulation=self.reg,
            year=2024,
            paper_type='regular',
            cloudinary_public_id='abhyas/papers/keep.pdf',
            cloudinary_resource_type='raw',
            sha256_checksum='b' * 64,
        )
        new_bytes = make_valid_pdf_bytes(b'orphan-candidate')
        mock_upload.return_value = {
            'public_id': 'abhyas/papers/new_orphan.pdf',
            'resource_type': 'raw',
            'secure_url': 'https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/papers/new_orphan.pdf',
            'bytes': len(new_bytes),
            'format': 'pdf',
        }
        mock_destroy.return_value = {'result': 'ok'}

        new_file = SimpleUploadedFile('fail.pdf', new_bytes, content_type='application/pdf')
        with patch.object(Paper, 'save', side_effect=RuntimeError('DB write error')):
            with self.assertRaises(RuntimeError):
                replace_paper_file(paper, new_file)

        mock_destroy.assert_called_once_with(
            'abhyas/papers/new_orphan.pdf',
            resource_type='raw',
            invalidate=True,
        )

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.destroy')
    def test_delete_paper_with_asset(self, mock_destroy):
        mock_destroy.return_value = {'result': 'ok'}
        paper = Paper.objects.create(
            subject=self.subject,
            regulation=self.reg,
            year=2024,
            paper_type='mid',
            cloudinary_public_id='abhyas/papers/to_delete.pdf',
            cloudinary_resource_type='raw',
        )
        with self.captureOnCommitCallbacks(execute=True):
            delete_paper_with_asset(paper)

        self.assertFalse(Paper.objects.filter(pk=paper.pk).exists())
        mock_destroy.assert_called_once_with(
            'abhyas/papers/to_delete.pdf',
            resource_type='raw',
            invalidate=True,
        )

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.upload')
    def test_upload_iq_attachment_supports_image(self, mock_upload):
        png_bytes = make_valid_png_bytes()
        mock_upload.return_value = {
            'public_id': 'abhyas/iq_attachments/diagram1',
            'resource_type': 'image',
            'secure_url': 'https://res.cloudinary.com/demo-cloud/image/upload/abhyas/iq_attachments/diagram1.png',
            'bytes': len(png_bytes),
            'format': 'png',
        }
        img_file = SimpleUploadedFile('diagram.png', png_bytes, content_type='image/png')
        res = upload_iq_attachment(img_file)
        self.assertEqual(res.resource_type, 'image')
        self.assertEqual(res.file_format, 'png')
