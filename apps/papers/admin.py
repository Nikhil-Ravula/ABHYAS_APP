"""Django Admin configuration for Papers and Important Questions with automatic Cloudinary uploads."""
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.html import format_html

from apps.uploads.services.cloudinary_service import (
    CloudinaryConfigError,
    CloudinaryServiceError,
    delete_asset,
    upload_iq_attachment,
    upload_pdf,
)
from apps.uploads.services.validators import validate_attachment_file, validate_pdf_file

from .models import ImportantQuestion, Paper


class PaperAdminForm(forms.ModelForm):
    pdf_upload = forms.FileField(
        required=False,
        label='PDF File',
        help_text='Select a PDF file. It will be validated and uploaded to Cloudinary automatically.',
    )

    class Meta:
        model = Paper
        fields = (
            'subject',
            'regulation',
            'branches',
            'year',
            'paper_type',
            'title',
            'hashtags',
            'display_name',
            'is_active',
        )

    def clean(self):
        cleaned = super().clean()
        pdf_file = cleaned.get('pdf_upload')

        if not self.instance.pk and not pdf_file:
            self.add_error('pdf_upload', 'A PDF file is required when adding a new paper.')
            return cleaned

        if pdf_file:
            try:
                validation = validate_pdf_file(pdf_file)
            except DjangoValidationError as exc:
                self.add_error('pdf_upload', exc.messages)
                return cleaned

            dup_qs = Paper.objects.filter(
                sha256_checksum=validation.sha256_checksum,
                is_active=True,
            )
            if self.instance.pk:
                dup_qs = dup_qs.exclude(pk=self.instance.pk)
            if dup_qs.exists():
                self.add_error('pdf_upload', 'An active paper with this exact PDF file already exists.')

        return cleaned


@admin.register(Paper)
class PaperAdmin(admin.ModelAdmin):
    form = PaperAdminForm
    list_display = (
        'subject',
        'regulation',
        'year',
        'paper_type',
        'file_size_kb',
        'pdf_link',
        'is_active',
        'created_at',
    )
    list_filter = ('is_active', 'regulation', 'paper_type', 'year', 'branches')
    search_fields = ('subject__name', 'subject__code', 'hashtags', 'title', 'original_filename')
    autocomplete_fields = ('subject',)
    filter_horizontal = ('branches',)
    readonly_fields = (
        'cloudinary_public_id',
        'cloudinary_resource_type',
        'file_url',
        'original_filename',
        'file_size',
        'file_format',
        'sha256_checksum',
        'file_uploaded_at',
        'uploaded_by',
        'view_count',
        'download_count',
        'created_at',
        'updated_at',
    )
    fieldsets = (
        (
            'Academic Classification',
            {
                'fields': ('subject', 'regulation', 'branches', 'year', 'paper_type', 'title', 'hashtags'),
            },
        ),
        (
            'PDF Upload & Delivery',
            {
                'fields': (
                    'pdf_upload',
                    'file_url',
                    'original_filename',
                    'file_size',
                    'file_format',
                    'sha256_checksum',
                    'cloudinary_public_id',
                    'cloudinary_resource_type',
                    'file_uploaded_at',
                ),
            },
        ),
        (
            'Attribution & Status',
            {
                'fields': ('display_name', 'uploaded_by', 'is_active', 'view_count', 'download_count', 'created_at', 'updated_at'),
            },
        ),
    )

    @admin.display(description='Size (KB)')
    def file_size_kb(self, obj):
        return f'{obj.file_size / 1024:.1f}' if obj.file_size else '—'

    @admin.display(description='PDF')
    def pdf_link(self, obj):
        if obj.file_url:
            return format_html('<a href="{}" target="_blank" rel="noopener">Open PDF</a>', obj.file_url)
        return '—'

    def save_model(self, request, obj, form, change):
        if not obj.uploaded_by_id:
            obj.uploaded_by = request.user

        pdf_file = form.cleaned_data.get('pdf_upload')
        if not pdf_file:
            super().save_model(request, obj, form, change)
            return

        old_public_id = obj.cloudinary_public_id if change else None
        old_resource_type = obj.cloudinary_resource_type if change else 'raw'

        try:
            asset = upload_pdf(pdf_file, folder='abhyas/papers', check_duplicate=False)
        except (DjangoValidationError, CloudinaryConfigError, CloudinaryServiceError) as exc:
            self.message_user(request, f'Cloudinary upload failed: {exc}', level=messages.ERROR)
            raise

        obj.cloudinary_public_id = asset.public_id
        obj.cloudinary_resource_type = asset.resource_type
        obj.file_url = asset.secure_url
        obj.original_filename = asset.original_filename
        obj.file_size = asset.file_size
        obj.file_format = asset.file_format
        obj.sha256_checksum = asset.sha256_checksum
        obj.file_uploaded_at = asset.uploaded_at

        try:
            with transaction.atomic():
                super().save_model(request, obj, form, change)
                if old_public_id and old_public_id != asset.public_id:
                    transaction.on_commit(
                        lambda: delete_asset(old_public_id, resource_type=old_resource_type or 'raw')
                    )
        except Exception:
            delete_asset(asset.public_id, resource_type=asset.resource_type)
            raise

    def delete_model(self, request, obj):
        public_id = obj.cloudinary_public_id
        resource_type = obj.cloudinary_resource_type or 'raw'
        with transaction.atomic():
            super().delete_model(request, obj)
            if public_id:
                transaction.on_commit(lambda: delete_asset(public_id, resource_type=resource_type))

    def delete_queryset(self, request, queryset):
        assets = [
            (p.cloudinary_public_id, p.cloudinary_resource_type or 'raw')
            for p in queryset
            if p.cloudinary_public_id
        ]
        with transaction.atomic():
            super().delete_queryset(request, queryset)
            if assets:
                transaction.on_commit(
                    lambda: [delete_asset(pid, resource_type=rtype) for pid, rtype in assets]
                )


class ImportantQuestionAdminForm(forms.ModelForm):
    attachment_upload = forms.FileField(
        required=False,
        label='Attachment (Optional Image or PDF)',
        help_text='Optional diagram image (PNG/JPG/WEBP) or PDF uploaded to Cloudinary.',
    )

    class Meta:
        model = ImportantQuestion
        fields = (
            'subject',
            'regulation',
            'branches',
            'unit',
            'question_type',
            'question_number',
            'question_text',
            'hashtags',
            'is_active',
        )

    def clean(self):
        cleaned = super().clean()
        attachment = cleaned.get('attachment_upload')
        q_text = (cleaned.get('question_text') or '').strip()

        if attachment:
            try:
                validate_attachment_file(attachment)
            except DjangoValidationError as exc:
                self.add_error('attachment_upload', exc.messages)
                return cleaned

        has_existing = bool(self.instance.pk and self.instance.attachment_url)
        if not q_text and not attachment and not has_existing:
            raise forms.ValidationError('Provide question text or upload an attachment.')

        return cleaned


@admin.register(ImportantQuestion)
class ImportantQuestionAdmin(admin.ModelAdmin):
    form = ImportantQuestionAdminForm
    list_display = (
        'subject',
        'regulation',
        'unit',
        'question_type',
        'question_number',
        'has_attachment',
        'is_active',
    )
    list_filter = ('is_active', 'regulation', 'unit', 'question_type', 'branches')
    search_fields = ('subject__name', 'subject__code', 'question_text', 'hashtags')
    autocomplete_fields = ('subject',)
    filter_horizontal = ('branches',)
    readonly_fields = (
        'attachment_public_id',
        'attachment_resource_type',
        'attachment_url',
        'attachment_filename',
        'attachment_size',
        'attachment_format',
        'uploaded_by',
        'created_at',
        'updated_at',
    )

    @admin.display(boolean=True, description='Attachment')
    def has_attachment(self, obj):
        return bool(obj.attachment_url)

    def save_model(self, request, obj, form, change):
        if not obj.uploaded_by_id:
            obj.uploaded_by = request.user

        attachment = form.cleaned_data.get('attachment_upload')
        if not attachment:
            super().save_model(request, obj, form, change)
            return

        old_pid = obj.attachment_public_id if change else ''
        old_rtype = obj.attachment_resource_type if change else 'image'

        asset = upload_iq_attachment(attachment, folder='abhyas/iq_attachments')
        obj.attachment_public_id = asset.public_id
        obj.attachment_resource_type = asset.resource_type
        obj.attachment_url = asset.secure_url
        obj.attachment_filename = asset.original_filename
        obj.attachment_size = asset.file_size
        obj.attachment_format = asset.file_format

        try:
            with transaction.atomic():
                super().save_model(request, obj, form, change)
                if old_pid and old_pid != asset.public_id:
                    transaction.on_commit(lambda: delete_asset(old_pid, resource_type=old_rtype or 'image'))
        except Exception:
            delete_asset(asset.public_id, resource_type=asset.resource_type)
            raise

    def delete_model(self, request, obj):
        pid = obj.attachment_public_id
        rtype = obj.attachment_resource_type or 'image'
        with transaction.atomic():
            super().delete_model(request, obj)
            if pid:
                transaction.on_commit(lambda: delete_asset(pid, resource_type=rtype))

    def delete_queryset(self, request, queryset):
        assets = [
            (q.attachment_public_id, q.attachment_resource_type or 'image')
            for q in queryset
            if q.attachment_public_id
        ]
        with transaction.atomic():
            super().delete_queryset(request, queryset)
            if assets:
                transaction.on_commit(
                    lambda: [delete_asset(pid, resource_type=rtype) for pid, rtype in assets]
                )

