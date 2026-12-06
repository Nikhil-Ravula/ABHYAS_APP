"""Content-based file validators for PDFs and images."""
import hashlib
import io
import os
import re
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

ALLOWED_IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}
FILENAME_SAFE_RE = re.compile(r'[^A-Za-z0-9._-]+')


@dataclass(frozen=True)
class FileValidationResult:
    sanitized_filename: str
    extension: str
    file_size: int
    sha256_checksum: str
    file_format: str
    resource_type: str


def sanitize_filename(raw_name: str, default_name: str = 'upload.bin') -> str:
    """Return a safe basename without path traversal or control characters."""
    base = os.path.basename((raw_name or '').strip().replace('\\', '/'))
    cleaned = FILENAME_SAFE_RE.sub('_', base).strip('._')
    if not cleaned:
        return default_name
    if len(cleaned) > 180:
        stem, ext = os.path.splitext(cleaned)
        cleaned = f'{stem[:180 - len(ext)]}{ext}'
    return cleaned


def _read_and_hash(uploaded_file, max_bytes: int) -> tuple[bytes, str]:
    """Read uploaded file bytes safely, enforcing size bounds and computing SHA-256."""
    if uploaded_file is None:
        raise ValidationError('No file was provided.')

    if hasattr(uploaded_file, 'seek'):
        uploaded_file.seek(0)

    size = getattr(uploaded_file, 'size', None)
    if size is not None and size <= 0:
        raise ValidationError('Uploaded file is empty.')
    if size is not None and size > max_bytes:
        limit_mb = max_bytes / (1024 * 1024)
        raise ValidationError(f'File size exceeds the {limit_mb:.0f} MB limit.')

    hasher = hashlib.sha256()
    buffer = io.BytesIO()
    total_read = 0

    if hasattr(uploaded_file, 'chunks'):
        iterator = uploaded_file.chunks()
    else:
        iterator = iter(lambda: uploaded_file.read(65536), b'')

    for chunk in iterator:
        if not chunk:
            continue
        total_read += len(chunk)
        if total_read > max_bytes:
            limit_mb = max_bytes / (1024 * 1024)
            raise ValidationError(f'File size exceeds the {limit_mb:.0f} MB limit.')
        hasher.update(chunk)
        buffer.write(chunk)

    if total_read <= 0:
        raise ValidationError('Uploaded file is empty.')

    if hasattr(uploaded_file, 'seek'):
        uploaded_file.seek(0)

    return buffer.getvalue(), hasher.hexdigest()


def validate_pdf_file(uploaded_file) -> FileValidationResult:
    """Validate that an uploaded file is a genuine PDF within size limits."""
    raw_name = getattr(uploaded_file, 'name', '') or 'document.pdf'
    safe_name = sanitize_filename(raw_name, default_name='document.pdf')
    ext = os.path.splitext(safe_name)[1].lower().lstrip('.')
    if ext != 'pdf':
        raise ValidationError('Only PDF (.pdf) files are allowed.')

    max_bytes = getattr(settings, 'MAX_PDF_UPLOAD_BYTES', 25 * 1024 * 1024)
    data, checksum = _read_and_hash(uploaded_file, max_bytes)

    header = data[:1024].lstrip(b'\xef\xbb\xbf\r\n\t ')
    if not header.startswith(b'%PDF-'):
        raise ValidationError('Invalid PDF file: missing %PDF- file signature.')

    tail = data[-4096:] if len(data) > 4096 else data
    if b'%%EOF' not in tail:
        raise ValidationError('Invalid or truncated PDF file: missing %%EOF marker.')

    return FileValidationResult(
        sanitized_filename=safe_name,
        extension='pdf',
        file_size=len(data),
        sha256_checksum=checksum,
        file_format='pdf',
        resource_type='raw',
    )


def validate_image_file(uploaded_file) -> FileValidationResult:
    """Validate that an uploaded file is a real JPEG/PNG/WEBP image."""
    raw_name = getattr(uploaded_file, 'name', '') or 'image.png'
    safe_name = sanitize_filename(raw_name, default_name='image.png')
    ext = os.path.splitext(safe_name)[1].lower().lstrip('.')
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(
            f'Image format .{ext or "unknown"} is not allowed. Allowed: {", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))}.'
        )

    max_bytes = getattr(settings, 'MAX_IMAGE_UPLOAD_BYTES', 10 * 1024 * 1024)
    data, checksum = _read_and_hash(uploaded_file, max_bytes)

    try:
        with Image.open(io.BytesIO(data)) as img:
            img_format = (img.format or '').upper()
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValidationError('Invalid or corrupted image file.') from exc

    if img_format not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError(f'Unsupported image content format: {img_format or "unknown"}.')

    return FileValidationResult(
        sanitized_filename=safe_name,
        extension=ext,
        file_size=len(data),
        sha256_checksum=checksum,
        file_format=img_format.lower(),
        resource_type='image',
    )


def validate_attachment_file(uploaded_file) -> FileValidationResult:
    """Validate an IQ attachment (either a PDF or an allowed image)."""
    raw_name = getattr(uploaded_file, 'name', '') or ''
    ext = os.path.splitext(raw_name)[1].lower().lstrip('.')
    if ext == 'pdf':
        return validate_pdf_file(uploaded_file)
    if ext in ALLOWED_IMAGE_EXTENSIONS:
        return validate_image_file(uploaded_file)
    raise ValidationError('Attachment must be a PDF, JPG, JPEG, PNG, or WEBP file.')

