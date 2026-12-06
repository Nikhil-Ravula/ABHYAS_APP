"""Cloudinary upload, replacement, and deletion service (backend-only)."""
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone as dt_timezone

import cloudinary
import cloudinary.uploader
import cloudinary.utils
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.papers.models import Paper
from apps.uploads.services.validators import (
    FileValidationResult,
    validate_attachment_file,
    validate_pdf_file,
)

logger = logging.getLogger(__name__)

PLACEHOLDER_VALUES = {
    '',
    'your-cloud-name',
    'your-api-key',
    'your-api-secret',
}


class CloudinaryConfigError(RuntimeError):
    """Raised when Cloudinary credentials are missing or placeholders."""


class CloudinaryServiceError(RuntimeError):
    """Raised when a Cloudinary upload or remote operation fails."""


@dataclass(frozen=True)
class CloudinaryUploadResult:
    public_id: str
    resource_type: str
    secure_url: str
    original_filename: str
    file_size: int
    file_format: str
    sha256_checksum: str
    uploaded_at: datetime


def is_cloudinary_configured() -> bool:
    cloud_name = (getattr(settings, 'CLOUDINARY_CLOUD_NAME', '') or '').strip()
    api_key = (getattr(settings, 'CLOUDINARY_API_KEY', '') or '').strip()
    api_secret = (getattr(settings, 'CLOUDINARY_API_SECRET', '') or '').strip()
    return (
        cloud_name not in PLACEHOLDER_VALUES
        and api_key not in PLACEHOLDER_VALUES
        and api_secret not in PLACEHOLDER_VALUES
    )


def configure_cloudinary() -> None:
    """Configure the Cloudinary SDK from Django settings and proxy env vars."""
    if not is_cloudinary_configured():
        raise CloudinaryConfigError(
            'Cloudinary credentials are not configured. Set CLOUDINARY_CLOUD_NAME, '
            'CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET in your environment.'
        )

    config_kwargs = {
        'cloud_name': settings.CLOUDINARY_CLOUD_NAME.strip(),
        'api_key': settings.CLOUDINARY_API_KEY.strip(),
        'api_secret': settings.CLOUDINARY_API_SECRET.strip(),
        'secure': True,
    }

    proxy_url = (
        os.environ.get('HTTPS_PROXY')
        or os.environ.get('https_proxy')
        or os.environ.get('HTTP_PROXY')
        or os.environ.get('http_proxy')
    )
    if proxy_url:
        config_kwargs['api_proxy'] = proxy_url.strip()

    cfg = cloudinary.config(**config_kwargs)
    if proxy_url:
        # cloudinary.uploader caches _http at import time before proxy config is applied.
        cloudinary.uploader._http = cloudinary.utils.get_http_connector(cfg, cloudinary.CERT_KWARGS)


def _upload_validated_file(
    uploaded_file,
    validation: FileValidationResult,
    folder: str,
) -> CloudinaryUploadResult:
    """Upload a pre-validated file stream to Cloudinary."""
    configure_cloudinary()

    if hasattr(uploaded_file, 'seek'):
        uploaded_file.seek(0)

    asset_name = f'{uuid.uuid4().hex}.{validation.extension}'
    try:
        response = cloudinary.uploader.upload(
            uploaded_file,
            resource_type=validation.resource_type,
            folder=folder.strip('/'),
            public_id=asset_name,
            overwrite=False,
            unique_filename=False,
            access_mode='public',
        )
    except Exception as exc:
        logger.error('Cloudinary upload failed for folder=%s: %s', folder, exc)
        raise CloudinaryServiceError(f'Cloudinary upload failed: {exc}') from exc

    public_id = response.get('public_id')
    secure_url = response.get('secure_url')
    if not public_id or not secure_url:
        raise CloudinaryServiceError('Cloudinary response missing public_id or secure_url.')

    return CloudinaryUploadResult(
        public_id=public_id,
        resource_type=response.get('resource_type', validation.resource_type),
        secure_url=secure_url,
        original_filename=validation.sanitized_filename,
        file_size=int(response.get('bytes') or validation.file_size),
        file_format=response.get('format') or validation.file_format,
        sha256_checksum=validation.sha256_checksum,
        uploaded_at=datetime.now(dt_timezone.utc),
    )


def upload_pdf(
    uploaded_file,
    folder: str = 'abhyas/papers',
    check_duplicate: bool = True,
) -> CloudinaryUploadResult:
    """Validate and upload a PDF question paper to Cloudinary."""
    validation = validate_pdf_file(uploaded_file)

    if check_duplicate and Paper.objects.filter(
        sha256_checksum=validation.sha256_checksum,
        is_active=True,
    ).exists():
        raise ValidationError('A paper with this exact PDF file already exists.')

    return _upload_validated_file(uploaded_file, validation, folder=folder)


def upload_iq_attachment(
    uploaded_file,
    folder: str = 'abhyas/iq_attachments',
) -> CloudinaryUploadResult:
    """Validate and upload an Important Question image or PDF attachment."""
    validation = validate_attachment_file(uploaded_file)
    return _upload_validated_file(uploaded_file, validation, folder=folder)


def delete_asset(public_id: str, resource_type: str = 'raw') -> bool:
    """Delete an asset from Cloudinary safely without raising on already-missing files."""
    if not public_id:
        return False

    try:
        configure_cloudinary()
        result = cloudinary.uploader.destroy(
            public_id,
            resource_type=resource_type or 'raw',
            invalidate=True,
        )
        status = result.get('result')
        if status in ('ok', 'not found'):
            return True
        logger.warning('Unexpected Cloudinary destroy result for %s: %s', public_id, result)
        return False
    except Exception as exc:
        logger.warning('Failed to delete Cloudinary asset %s: %s', public_id, exc)
        return False


def replace_paper_file(
    paper: Paper,
    new_uploaded_file,
    check_duplicate: bool = True,
) -> Paper:
    """
    Safely replace a Paper's PDF on Cloudinary and update DB metadata.
    Cleans up the new asset if the DB commit fails, and removes the old asset
    only after the transaction commits.
    """
    validation = validate_pdf_file(new_uploaded_file)
    if check_duplicate and Paper.objects.filter(
        sha256_checksum=validation.sha256_checksum,
        is_active=True,
    ).exclude(pk=paper.pk).exists():
        raise ValidationError('Another active paper already uses this exact PDF file.')

    new_asset = _upload_validated_file(new_uploaded_file, validation, folder='abhyas/papers')
    old_public_id = paper.cloudinary_public_id
    old_resource_type = paper.cloudinary_resource_type or 'raw'

    try:
        with transaction.atomic():
            paper.cloudinary_public_id = new_asset.public_id
            paper.cloudinary_resource_type = new_asset.resource_type
            paper.file_url = new_asset.secure_url
            paper.original_filename = new_asset.original_filename
            paper.file_size = new_asset.file_size
            paper.file_format = new_asset.file_format
            paper.sha256_checksum = new_asset.sha256_checksum
            paper.file_uploaded_at = new_asset.uploaded_at
            paper.save(
                update_fields=[
                    'cloudinary_public_id',
                    'cloudinary_resource_type',
                    'file_url',
                    'original_filename',
                    'file_size',
                    'file_format',
                    'sha256_checksum',
                    'file_uploaded_at',
                    'updated_at',
                ]
            )
            if old_public_id and old_public_id != new_asset.public_id:
                transaction.on_commit(
                    lambda: delete_asset(old_public_id, resource_type=old_resource_type)
                )
    except Exception:
        # Roll back newly uploaded Cloudinary asset to prevent orphaned files.
        delete_asset(new_asset.public_id, resource_type=new_asset.resource_type)
        raise

    return paper


def delete_paper_with_asset(paper: Paper) -> None:
    """Delete a Paper row and remove its Cloudinary PDF after commit."""
    public_id = paper.cloudinary_public_id
    resource_type = paper.cloudinary_resource_type or 'raw'
    with transaction.atomic():
        paper.delete()
        if public_id:
            transaction.on_commit(lambda: delete_asset(public_id, resource_type=resource_type))

