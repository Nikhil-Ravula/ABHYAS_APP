"""Transactional review and publishing services for student PYQ/IQ submissions."""
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.academics.models import Subject
from apps.papers.models import ImportantQuestion, Paper
from apps.uploads.models import IQSubmission, PYQSubmission, SubmissionStatus
from apps.uploads.services.cloudinary_service import delete_asset


def resolve_or_create_subject(
    subject_obj: Subject | None,
    subject_name: str,
    subject_code: str,
    regulation,
    branches,
    hashtags: str = '',
) -> Subject:
    """Return an existing Subject or create one cleanly, attaching branch/regulation links."""
    if subject_obj is None:
        cleaned_name = ' '.join((subject_name or '').split())
        cleaned_code = (subject_code or '').strip().upper()
        if cleaned_code:
            subject_obj = Subject.objects.filter(code__iexact=cleaned_code).first()
        if subject_obj is None and cleaned_name:
            subject_obj = Subject.objects.filter(name__iexact=cleaned_name).first()
        if subject_obj is None:
            subject_obj = Subject.objects.create(
                name=cleaned_name,
                code=cleaned_code,
                hashtags=(hashtags or '').strip(),
            )

    if regulation is not None:
        subject_obj.regulations.add(regulation)
    if branches:
        subject_obj.branches.add(*branches)
    return subject_obj


def review_pyq_submission(
    submission: PYQSubmission,
    action: str,
    reviewer,
    review_note: str = '',
) -> PYQSubmission:
    """Accept (publish Paper) or reject a pending PYQ submission."""
    if submission.status != SubmissionStatus.PENDING:
        raise ValidationError({'detail': f'Submission is already {submission.status}.'})

    now = timezone.now()
    with transaction.atomic():
        submission.reviewed_by = reviewer
        submission.reviewed_at = now
        submission.review_note = (review_note or '').strip()

        if action == 'reject':
            submission.status = SubmissionStatus.REJECTED
            submission.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note', 'updated_at'])
            public_id = submission.cloudinary_public_id
            resource_type = submission.cloudinary_resource_type or 'raw'
            if public_id:
                transaction.on_commit(lambda: delete_asset(public_id, resource_type=resource_type))
            return submission

        branches = list(submission.branches.all())
        subject = resolve_or_create_subject(
            submission.subject,
            submission.subject_name,
            submission.subject_code,
            submission.regulation,
            branches,
            submission.hashtags,
        )

        if submission.cloudinary_public_id and Paper.objects.filter(
            cloudinary_public_id=submission.cloudinary_public_id
        ).exists():
            raise ValidationError({'detail': 'This Cloudinary asset is already linked to a published paper.'})

        paper = Paper.objects.create(
            subject=subject,
            regulation=submission.regulation,
            year=submission.year,
            paper_type=submission.paper_type,
            hashtags=submission.hashtags,
            cloudinary_public_id=submission.cloudinary_public_id or None,
            cloudinary_resource_type=submission.cloudinary_resource_type or 'raw',
            file_url=submission.file_url,
            original_filename=submission.original_filename,
            file_size=submission.file_size,
            file_format=submission.file_format,
            sha256_checksum=submission.sha256_checksum,
            file_uploaded_at=submission.created_at,
            uploaded_by=submission.submitter,
            display_name=submission.display_name,
        )
        if branches:
            paper.branches.set(branches)

        submission.subject = subject
        submission.status = SubmissionStatus.ACCEPTED
        submission.published_paper = paper
        submission.save(
            update_fields=[
                'subject',
                'status',
                'published_paper',
                'reviewed_by',
                'reviewed_at',
                'review_note',
                'updated_at',
            ]
        )
    return submission


def review_iq_submission(
    submission: IQSubmission,
    action: str,
    reviewer,
    review_note: str = '',
) -> IQSubmission:
    """Accept (publish ImportantQuestions) or reject a pending IQ submission."""
    if submission.status != SubmissionStatus.PENDING:
        raise ValidationError({'detail': f'Submission is already {submission.status}.'})

    now = timezone.now()
    with transaction.atomic():
        submission.reviewed_by = reviewer
        submission.reviewed_at = now
        submission.review_note = (review_note or '').strip()

        if action == 'reject':
            submission.status = SubmissionStatus.REJECTED
            submission.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note', 'updated_at'])
            assets = [
                (q.attachment_public_id, q.attachment_resource_type or 'image')
                for q in submission.questions.all()
                if q.attachment_public_id
            ]
            if assets:
                transaction.on_commit(
                    lambda: [delete_asset(pid, resource_type=rtype) for pid, rtype in assets]
                )
            return submission

        branches = list(submission.branches.all())
        subject = resolve_or_create_subject(
            submission.subject,
            submission.subject_name,
            submission.subject_code,
            submission.regulation,
            branches,
            submission.hashtags,
        )

        max_num = (
            ImportantQuestion.objects.filter(
                subject=subject,
                regulation=submission.regulation,
                unit=submission.unit,
                question_type=submission.question_type,
            ).aggregate(max_q=Max('question_number'))['max_q']
            or 0
        )

        for offset, q in enumerate(submission.questions.all().order_by('question_number'), start=1):
            iq = ImportantQuestion.objects.create(
                subject=subject,
                regulation=submission.regulation,
                unit=submission.unit,
                question_type=submission.question_type,
                question_number=max_num + offset,
                question_text=q.question_text,
                hashtags=submission.hashtags,
                attachment_public_id=q.attachment_public_id,
                attachment_resource_type=q.attachment_resource_type,
                attachment_url=q.attachment_url,
                attachment_filename=q.attachment_filename,
                attachment_size=q.attachment_size,
                attachment_format=q.attachment_format,
                uploaded_by=submission.submitter,
            )
            if branches:
                iq.branches.set(branches)

        submission.subject = subject
        submission.status = SubmissionStatus.ACCEPTED
        submission.save(
            update_fields=['subject', 'status', 'reviewed_by', 'reviewed_at', 'review_note', 'updated_at']
        )
    return submission

