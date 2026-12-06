"""Serializers for student PYQ/IQ submissions, admin review, and direct staff uploads."""
import json

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Max
from rest_framework import serializers

from apps.academics.models import Branch, Regulation, Subject
from apps.papers.models import ImportantQuestion, Paper
from apps.uploads.models import (
    IQSubmission,
    IQSubmissionQuestion,
    PYQSubmission,
    SubmissionStatus,
)
from apps.uploads.services.cloudinary_service import (
    CloudinaryConfigError,
    CloudinaryServiceError,
    delete_asset,
    upload_iq_attachment,
    upload_pdf,
)
from apps.uploads.services.review_service import resolve_or_create_subject


def _parse_branches(raw_values) -> list[Branch]:
    if not raw_values:
        return []
    if isinstance(raw_values, str):
        items = [v.strip() for v in raw_values.split(',') if v.strip()]
    else:
        items = [str(v).strip() for v in raw_values if str(v).strip()]

    branches = []
    for item in items:
        if item.isdigit():
            branch = Branch.objects.filter(pk=int(item), is_active=True).first()
        else:
            branch = Branch.objects.filter(code__iexact=item, is_active=True).first()
        if branch is None:
            raise serializers.ValidationError(f'Invalid branch: {item}')
        if branch not in branches:
            branches.append(branch)
    return branches


def _parse_regulation(raw_value) -> Regulation:
    val = str(raw_value or '').strip()
    if not val:
        raise serializers.ValidationError('Regulation is required.')
    reg = (
        Regulation.objects.filter(pk=int(val), is_active=True).first()
        if val.isdigit()
        else Regulation.objects.filter(code__iexact=val, is_active=True).first()
    )
    if reg is None:
        raise serializers.ValidationError(f'Invalid regulation: {val}')
    return reg


class PYQSubmissionSerializer(serializers.ModelSerializer):
    submitter_username = serializers.CharField(source='submitter.username', read_only=True)
    regulation_code = serializers.CharField(source='regulation.code', read_only=True)
    branch_codes = serializers.SlugRelatedField(
        source='branches', many=True, read_only=True, slug_field='code'
    )

    class Meta:
        model = PYQSubmission
        fields = (
            'id',
            'submitter_username',
            'subject',
            'subject_name',
            'subject_code',
            'regulation',
            'regulation_code',
            'branch_codes',
            'year',
            'paper_type',
            'hashtags',
            'file_url',
            'original_filename',
            'file_size',
            'file_format',
            'show_name',
            'display_name',
            'status',
            'review_note',
            'reviewed_at',
            'published_paper',
            'created_at',
        )


class PYQSubmissionCreateSerializer(serializers.Serializer):
    subject = serializers.PrimaryKeyRelatedField(
        queryset=Subject.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    subject_name = serializers.CharField(max_length=180, required=False, allow_blank=True, default='')
    subject_code = serializers.CharField(max_length=32, required=False, allow_blank=True, default='')
    regulation = serializers.CharField()
    branches = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )
    year = serializers.IntegerField(min_value=1990, max_value=2100)
    paper_type = serializers.ChoiceField(choices=Paper.PAPER_TYPES)
    hashtags = serializers.CharField(max_length=500, required=False, allow_blank=True, default='')
    show_name = serializers.BooleanField(required=False, default=False)
    file = serializers.FileField(write_only=True)

    def validate(self, attrs):
        if not attrs.get('subject') and not attrs.get('subject_name', '').strip():
            raise serializers.ValidationError({'subject_name': 'Provide subject or subject_name.'})
        attrs['regulation_obj'] = _parse_regulation(attrs['regulation'])
        attrs['branch_objs'] = _parse_branches(attrs.get('branches', []))
        return attrs

    def create(self, validated_data):
        user = self.context['request'].user
        uploaded_file = validated_data['file']

        try:
            asset = upload_pdf(uploaded_file, folder='abhyas/pending_pyq', check_duplicate=True)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'file': exc.messages}) from exc
        except (CloudinaryConfigError, CloudinaryServiceError) as exc:
            raise serializers.ValidationError({'file': str(exc)}) from exc

        if PYQSubmission.objects.filter(
            sha256_checksum=asset.sha256_checksum,
            status=SubmissionStatus.PENDING,
        ).exists():
            delete_asset(asset.public_id, resource_type=asset.resource_type)
            raise serializers.ValidationError({'file': 'This exact PDF is already pending admin review.'})

        show_name = validated_data.get('show_name', False)
        display_name = user.display_label if show_name else 'ABHYAS Contributor'

        subject_obj = validated_data.get('subject')
        subject_name = (
            subject_obj.name if subject_obj else validated_data['subject_name'].strip()
        )
        subject_code = (
            subject_obj.code if subject_obj else validated_data.get('subject_code', '').strip().upper()
        )

        try:
            with transaction.atomic():
                submission = PYQSubmission.objects.create(
                    submitter=user,
                    subject=subject_obj,
                    subject_name=subject_name,
                    subject_code=subject_code,
                    regulation=validated_data['regulation_obj'],
                    year=validated_data['year'],
                    paper_type=validated_data['paper_type'],
                    hashtags=validated_data.get('hashtags', '').strip(),
                    cloudinary_public_id=asset.public_id,
                    cloudinary_resource_type=asset.resource_type,
                    file_url=asset.secure_url,
                    original_filename=asset.original_filename,
                    file_size=asset.file_size,
                    file_format=asset.file_format,
                    sha256_checksum=asset.sha256_checksum,
                    show_name=show_name,
                    display_name=display_name,
                )
                if validated_data['branch_objs']:
                    submission.branches.set(validated_data['branch_objs'])
        except Exception:
            delete_asset(asset.public_id, resource_type=asset.resource_type)
            raise

        return submission


class IQSubmissionQuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = IQSubmissionQuestion
        fields = (
            'id',
            'question_number',
            'question_text',
            'attachment_url',
            'attachment_filename',
            'attachment_format',
        )


class IQSubmissionSerializer(serializers.ModelSerializer):
    submitter_username = serializers.CharField(source='submitter.username', read_only=True)
    regulation_code = serializers.CharField(source='regulation.code', read_only=True)
    branch_codes = serializers.SlugRelatedField(
        source='branches', many=True, read_only=True, slug_field='code'
    )
    questions = IQSubmissionQuestionSerializer(many=True, read_only=True)

    class Meta:
        model = IQSubmission
        fields = (
            'id',
            'submitter_username',
            'subject',
            'subject_name',
            'subject_code',
            'regulation',
            'regulation_code',
            'branch_codes',
            'unit',
            'question_type',
            'hashtags',
            'status',
            'review_note',
            'reviewed_at',
            'questions',
            'created_at',
        )


def _prepare_iq_questions(questions_data, request, folder: str):
    """Validate IQ items and upload optional per-question attachments to Cloudinary."""
    uploaded_assets = []
    prepared_questions = []
    try:
        for idx, item in enumerate(questions_data, start=1):
            if not isinstance(item, dict):
                raise serializers.ValidationError({'questions': 'Each question must be an object.'})
            q_num = int(item.get('question_number') or idx)
            q_text = str(item.get('question_text') or '').strip()
            file_key = item.get('file_field') or f'file_{q_num}'
            q_file = request.FILES.get(file_key)

            if not q_text and not q_file:
                raise serializers.ValidationError(
                    {'questions': f'Question {q_num} must include text or an attachment.'}
                )

            asset = None
            if q_file is not None:
                try:
                    asset = upload_iq_attachment(q_file, folder=folder)
                except DjangoValidationError as exc:
                    raise serializers.ValidationError({file_key: exc.messages}) from exc
                except (CloudinaryConfigError, CloudinaryServiceError) as exc:
                    raise serializers.ValidationError({file_key: str(exc)}) from exc
                uploaded_assets.append((asset.public_id, asset.resource_type))

            prepared_questions.append((q_num, q_text, asset))
    except Exception:
        for pid, rtype in uploaded_assets:
            delete_asset(pid, resource_type=rtype)
        raise
    return prepared_questions, uploaded_assets


class IQSubmissionCreateSerializer(serializers.Serializer):
    subject = serializers.PrimaryKeyRelatedField(
        queryset=Subject.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    subject_name = serializers.CharField(max_length=180, required=False, allow_blank=True, default='')
    subject_code = serializers.CharField(max_length=32, required=False, allow_blank=True, default='')
    regulation = serializers.CharField()
    branches = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )
    unit = serializers.IntegerField(min_value=1, max_value=5)
    question_type = serializers.ChoiceField(choices=ImportantQuestion.QUESTION_TYPES)
    hashtags = serializers.CharField(max_length=500, required=False, allow_blank=True, default='')
    questions = serializers.JSONField()

    def validate_questions(self, value):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError as exc:
                raise serializers.ValidationError('questions must be valid JSON.') from exc
        if not isinstance(value, list) or not value:
            raise serializers.ValidationError('At least one question is required.')
        return value

    def validate(self, attrs):
        if not attrs.get('subject') and not attrs.get('subject_name', '').strip():
            raise serializers.ValidationError({'subject_name': 'Provide subject or subject_name.'})
        attrs['regulation_obj'] = _parse_regulation(attrs['regulation'])
        attrs['branch_objs'] = _parse_branches(attrs.get('branches', []))
        return attrs

    def create(self, validated_data):
        request = self.context['request']
        user = request.user
        subject_obj = validated_data.get('subject')
        subject_name = (
            subject_obj.name if subject_obj else validated_data['subject_name'].strip()
        )
        subject_code = (
            subject_obj.code if subject_obj else validated_data.get('subject_code', '').strip().upper()
        )

        # Duplicate pending/accepted check
        if IQSubmission.objects.filter(
            subject_name__iexact=subject_name,
            regulation=validated_data['regulation_obj'],
            unit=validated_data['unit'],
            question_type=validated_data['question_type'],
            status__in=[SubmissionStatus.PENDING, SubmissionStatus.ACCEPTED],
        ).exists():
            raise serializers.ValidationError(
                {'detail': 'An IQ submission for this subject, regulation, unit, and type already exists.'}
            )

        prepared_questions, uploaded_assets = _prepare_iq_questions(
            validated_data['questions'],
            request,
            folder='abhyas/pending_iq',
        )
        try:
            with transaction.atomic():
                submission = IQSubmission.objects.create(
                    submitter=user,
                    subject=subject_obj,
                    subject_name=subject_name,
                    subject_code=subject_code,
                    regulation=validated_data['regulation_obj'],
                    unit=validated_data['unit'],
                    question_type=validated_data['question_type'],
                    hashtags=validated_data.get('hashtags', '').strip(),
                )
                if validated_data['branch_objs']:
                    submission.branches.set(validated_data['branch_objs'])

                for q_num, q_text, asset in prepared_questions:
                    IQSubmissionQuestion.objects.create(
                        submission=submission,
                        question_number=q_num,
                        question_text=q_text,
                        attachment_public_id=asset.public_id if asset else '',
                        attachment_resource_type=asset.resource_type if asset else '',
                        attachment_url=asset.secure_url if asset else '',
                        attachment_filename=asset.original_filename if asset else '',
                        attachment_size=asset.file_size if asset else 0,
                        attachment_format=asset.file_format if asset else '',
                    )
        except Exception:
            for pid, rtype in uploaded_assets:
                delete_asset(pid, resource_type=rtype)
            raise

        return submission


class ReviewDecisionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=('accept', 'reject'))
    review_note = serializers.CharField(required=False, allow_blank=True, default='')


class DirectPaperUploadSerializer(serializers.Serializer):
    """Staff/Admin direct PYQ upload & publish serializer."""

    subject = serializers.PrimaryKeyRelatedField(
        queryset=Subject.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    subject_name = serializers.CharField(max_length=180, required=False, allow_blank=True, default='')
    subject_code = serializers.CharField(max_length=32, required=False, allow_blank=True, default='')
    regulation = serializers.CharField()
    branches = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )
    year = serializers.IntegerField(min_value=1990, max_value=2100)
    paper_type = serializers.ChoiceField(choices=Paper.PAPER_TYPES)
    title = serializers.CharField(max_length=220, required=False, allow_blank=True, default='')
    hashtags = serializers.CharField(max_length=500, required=False, allow_blank=True, default='')
    display_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    file = serializers.FileField(write_only=True)

    def validate(self, attrs):
        if not attrs.get('subject') and not attrs.get('subject_name', '').strip():
            raise serializers.ValidationError({'subject_name': 'Provide subject or subject_name.'})
        attrs['regulation_obj'] = _parse_regulation(attrs['regulation'])
        attrs['branch_objs'] = _parse_branches(attrs.get('branches', []))
        return attrs

    def create(self, validated_data):
        user = self.context['request'].user
        try:
            asset = upload_pdf(validated_data['file'], folder='abhyas/papers', check_duplicate=True)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'file': exc.messages}) from exc
        except (CloudinaryConfigError, CloudinaryServiceError) as exc:
            raise serializers.ValidationError({'file': str(exc)}) from exc

        try:
            with transaction.atomic():
                subject = resolve_or_create_subject(
                    validated_data.get('subject'),
                    validated_data.get('subject_name', ''),
                    validated_data.get('subject_code', ''),
                    validated_data['regulation_obj'],
                    validated_data['branch_objs'],
                    validated_data.get('hashtags', ''),
                )
                paper = Paper.objects.create(
                    subject=subject,
                    regulation=validated_data['regulation_obj'],
                    year=validated_data['year'],
                    paper_type=validated_data['paper_type'],
                    title=validated_data.get('title', '').strip(),
                    hashtags=validated_data.get('hashtags', '').strip(),
                    cloudinary_public_id=asset.public_id,
                    cloudinary_resource_type=asset.resource_type,
                    file_url=asset.secure_url,
                    original_filename=asset.original_filename,
                    file_size=asset.file_size,
                    file_format=asset.file_format,
                    sha256_checksum=asset.sha256_checksum,
                    file_uploaded_at=asset.uploaded_at,
                    uploaded_by=user,
                    display_name=validated_data.get('display_name', '').strip(),
                )
                if validated_data['branch_objs']:
                    paper.branches.set(validated_data['branch_objs'])
        except Exception:
            delete_asset(asset.public_id, resource_type=asset.resource_type)
            raise

        return paper


class DirectImportantQuestionUploadSerializer(serializers.Serializer):
    """Staff/Admin direct Important Questions upload & publish serializer."""

    subject = serializers.PrimaryKeyRelatedField(
        queryset=Subject.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    subject_name = serializers.CharField(max_length=180, required=False, allow_blank=True, default='')
    subject_code = serializers.CharField(max_length=32, required=False, allow_blank=True, default='')
    regulation = serializers.CharField()
    branches = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )
    unit = serializers.IntegerField(min_value=1, max_value=5)
    question_type = serializers.ChoiceField(choices=ImportantQuestion.QUESTION_TYPES)
    hashtags = serializers.CharField(max_length=500, required=False, allow_blank=True, default='')
    questions = serializers.JSONField()

    def validate_questions(self, value):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError as exc:
                raise serializers.ValidationError('questions must be valid JSON.') from exc
        if not isinstance(value, list) or not value:
            raise serializers.ValidationError('At least one question is required.')
        return value

    def validate(self, attrs):
        if not attrs.get('subject') and not attrs.get('subject_name', '').strip():
            raise serializers.ValidationError({'subject_name': 'Provide subject or subject_name.'})
        attrs['regulation_obj'] = _parse_regulation(attrs['regulation'])
        attrs['branch_objs'] = _parse_branches(attrs.get('branches', []))
        return attrs

    def create(self, validated_data):
        request = self.context['request']
        user = request.user
        prepared_questions, uploaded_assets = _prepare_iq_questions(
            validated_data['questions'],
            request,
            folder='abhyas/important_questions',
        )

        created_items = []
        try:
            with transaction.atomic():
                subject = resolve_or_create_subject(
                    validated_data.get('subject'),
                    validated_data.get('subject_name', ''),
                    validated_data.get('subject_code', ''),
                    validated_data['regulation_obj'],
                    validated_data['branch_objs'],
                    validated_data.get('hashtags', ''),
                )
                max_num = (
                    ImportantQuestion.objects.filter(
                        subject=subject,
                        regulation=validated_data['regulation_obj'],
                        unit=validated_data['unit'],
                        question_type=validated_data['question_type'],
                    ).aggregate(max_q=Max('question_number'))['max_q']
                    or 0
                )

                for offset, (_q_num, q_text, asset) in enumerate(prepared_questions, start=1):
                    iq = ImportantQuestion.objects.create(
                        subject=subject,
                        regulation=validated_data['regulation_obj'],
                        unit=validated_data['unit'],
                        question_type=validated_data['question_type'],
                        question_number=max_num + offset,
                        question_text=q_text,
                        hashtags=validated_data.get('hashtags', '').strip(),
                        attachment_public_id=asset.public_id if asset else '',
                        attachment_resource_type=asset.resource_type if asset else '',
                        attachment_url=asset.secure_url if asset else '',
                        attachment_filename=asset.original_filename if asset else '',
                        attachment_size=asset.file_size if asset else 0,
                        attachment_format=asset.file_format if asset else '',
                        uploaded_by=user,
                    )
                    if validated_data['branch_objs']:
                        iq.branches.set(validated_data['branch_objs'])
                    created_items.append(iq)
        except Exception:
            for pid, rtype in uploaded_assets:
                delete_asset(pid, resource_type=rtype)
            raise

        return created_items

