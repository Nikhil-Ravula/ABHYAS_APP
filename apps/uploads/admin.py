"""Django Admin configuration for student PYQ/IQ submission review."""
from django.contrib import admin, messages
from django.db import transaction
from django.utils.html import format_html
from rest_framework.exceptions import ValidationError

from apps.uploads.services.cloudinary_service import delete_asset
from apps.uploads.services.review_service import review_iq_submission, review_pyq_submission

from .models import IQSubmission, IQSubmissionQuestion, PYQSubmission, SubmissionStatus


@admin.register(PYQSubmission)
class PYQSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        'subject_name',
        'regulation',
        'year',
        'paper_type',
        'submitter',
        'status',
        'preview_link',
        'created_at',
    )
    list_filter = ('status', 'regulation', 'paper_type', 'year')
    search_fields = ('subject_name', 'subject_code', 'submitter__username', 'hashtags')
    readonly_fields = (
        'submitter',
        'cloudinary_public_id',
        'cloudinary_resource_type',
        'file_url',
        'original_filename',
        'file_size',
        'file_format',
        'sha256_checksum',
        'reviewed_by',
        'reviewed_at',
        'published_paper',
        'created_at',
        'updated_at',
    )
    actions = ['accept_selected_submissions', 'reject_selected_submissions']

    @admin.display(description='Uploaded PDF')
    def preview_link(self, obj):
        if obj.file_url:
            return format_html('<a href="{}" target="_blank" rel="noopener">View PDF</a>', obj.file_url)
        return '—'

    @admin.action(description='Accept and publish selected PYQ submissions')
    def accept_selected_submissions(self, request, queryset):
        accepted = 0
        for sub in queryset.filter(status=SubmissionStatus.PENDING):
            try:
                review_pyq_submission(sub, 'accept', request.user)
                accepted += 1
            except ValidationError as exc:
                self.message_user(request, f'Submission #{sub.id}: {exc.detail}', level=messages.ERROR)
        if accepted:
            self.message_user(request, f'Accepted and published {accepted} PYQ submission(s).', level=messages.SUCCESS)

    @admin.action(description='Reject selected PYQ submissions')
    def reject_selected_submissions(self, request, queryset):
        rejected = 0
        for sub in queryset.filter(status=SubmissionStatus.PENDING):
            review_pyq_submission(sub, 'reject', request.user)
            rejected += 1
        if rejected:
            self.message_user(request, f'Rejected {rejected} PYQ submission(s).', level=messages.WARNING)

    def delete_model(self, request, obj):
        pid = obj.cloudinary_public_id if obj.status != SubmissionStatus.ACCEPTED else ''
        rtype = obj.cloudinary_resource_type or 'raw'
        with transaction.atomic():
            super().delete_model(request, obj)
            if pid:
                transaction.on_commit(lambda: delete_asset(pid, resource_type=rtype))


class IQSubmissionQuestionInline(admin.TabularInline):
    model = IQSubmissionQuestion
    extra = 0
    readonly_fields = ('question_number', 'question_text', 'attachment_url', 'attachment_filename')
    can_delete = False


@admin.register(IQSubmission)
class IQSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        'subject_name',
        'regulation',
        'unit',
        'question_type',
        'submitter',
        'status',
        'created_at',
    )
    list_filter = ('status', 'regulation', 'unit', 'question_type')
    search_fields = ('subject_name', 'subject_code', 'submitter__username', 'hashtags')
    readonly_fields = ('submitter', 'reviewed_by', 'reviewed_at', 'created_at', 'updated_at')
    inlines = [IQSubmissionQuestionInline]
    actions = ['accept_selected_iq_submissions', 'reject_selected_iq_submissions']

    @admin.action(description='Accept and publish selected IQ submissions')
    def accept_selected_iq_submissions(self, request, queryset):
        accepted = 0
        for sub in queryset.filter(status=SubmissionStatus.PENDING):
            review_iq_submission(sub, 'accept', request.user)
            accepted += 1
        if accepted:
            self.message_user(request, f'Accepted and published {accepted} IQ submission(s).', level=messages.SUCCESS)

    @admin.action(description='Reject selected IQ submissions')
    def reject_selected_iq_submissions(self, request, queryset):
        rejected = 0
        for sub in queryset.filter(status=SubmissionStatus.PENDING):
            review_iq_submission(sub, 'reject', request.user)
            rejected += 1
        if rejected:
            self.message_user(request, f'Rejected {rejected} IQ submission(s).', level=messages.WARNING)

