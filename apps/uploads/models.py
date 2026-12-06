"""Student contribution submission models pending admin approval."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.academics.models import Branch, Regulation, Subject
from apps.papers.models import ImportantQuestion, Paper


class SubmissionStatus(models.TextChoices):
    PENDING = 'pending', 'Pending'
    ACCEPTED = 'accepted', 'Accepted'
    REJECTED = 'rejected', 'Rejected'


class PYQSubmission(models.Model):
    """Student-submitted PYQ pending admin verification and publishing."""

    submitter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='pyq_submissions',
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pyq_submissions',
    )
    subject_name = models.CharField(max_length=180)
    subject_code = models.CharField(max_length=32, blank=True)
    regulation = models.ForeignKey(
        Regulation,
        on_delete=models.PROTECT,
        related_name='pyq_submissions',
    )
    branches = models.ManyToManyField(
        Branch,
        related_name='pyq_submissions',
        blank=True,
    )
    year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1990), MaxValueValidator(2100)],
    )
    paper_type = models.CharField(max_length=16, choices=Paper.PAPER_TYPES)
    hashtags = models.CharField(max_length=500, blank=True)

    # Cloudinary staging metadata
    cloudinary_public_id = models.CharField(max_length=191, blank=True)
    cloudinary_resource_type = models.CharField(max_length=20, default='raw')
    file_url = models.URLField(max_length=500, blank=True)
    original_filename = models.CharField(max_length=255, blank=True)
    file_size = models.PositiveBigIntegerField(default=0)
    file_format = models.CharField(max_length=20, default='pdf')
    sha256_checksum = models.CharField(max_length=64, blank=True)

    # Attribution & review lifecycle
    show_name = models.BooleanField(default=False)
    display_name = models.CharField(max_length=150, blank=True)
    status = models.CharField(
        max_length=16,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.PENDING,
        db_index=True,
    )
    review_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_pyq_submissions',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    published_paper = models.OneToOneField(
        Paper,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='source_submission',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['submitter', 'status']),
            models.Index(fields=['status', 'created_at']),
        ]

    def clean(self):
        super().clean()
        if not self.subject and not self.subject_name.strip():
            raise ValidationError('A subject or subject name is required.')

    def save(self, *args, **kwargs):
        if self.subject and not self.subject_name.strip():
            self.subject_name = self.subject.name
        if self.subject and not self.subject_code.strip():
            self.subject_code = self.subject.code
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f'{self.subject_name} ({self.year}) by {self.submitter.username} [{self.status}]'


class IQSubmission(models.Model):
    """Batch of student-submitted Important Questions pending admin approval."""

    submitter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='iq_submissions',
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='iq_submissions',
    )
    subject_name = models.CharField(max_length=180)
    subject_code = models.CharField(max_length=32, blank=True)
    regulation = models.ForeignKey(
        Regulation,
        on_delete=models.PROTECT,
        related_name='iq_submissions',
    )
    branches = models.ManyToManyField(
        Branch,
        related_name='iq_submissions',
        blank=True,
    )
    unit = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    question_type = models.CharField(max_length=10, choices=ImportantQuestion.QUESTION_TYPES)
    hashtags = models.CharField(max_length=500, blank=True)

    status = models.CharField(
        max_length=16,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.PENDING,
        db_index=True,
    )
    review_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_iq_submissions',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['submitter', 'status']),
            models.Index(fields=['status', 'created_at']),
        ]

    def save(self, *args, **kwargs):
        if self.subject and not self.subject_name.strip():
            self.subject_name = self.subject.name
        if self.subject and not self.subject_code.strip():
            self.subject_code = self.subject.code
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return (
            f'{self.subject_name} ({self.regulation.code}) '
            f'U{self.unit} {self.question_type} by {self.submitter.username} [{self.status}]'
        )


class IQSubmissionQuestion(models.Model):
    """Individual question item inside a student IQSubmission batch."""

    submission = models.ForeignKey(
        IQSubmission,
        on_delete=models.CASCADE,
        related_name='questions',
    )
    question_number = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    question_text = models.TextField(blank=True)

    attachment_public_id = models.CharField(max_length=191, blank=True)
    attachment_resource_type = models.CharField(max_length=20, blank=True)
    attachment_url = models.URLField(max_length=500, blank=True)
    attachment_filename = models.CharField(max_length=255, blank=True)
    attachment_size = models.PositiveBigIntegerField(default=0)
    attachment_format = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ['question_number']
        constraints = [
            models.UniqueConstraint(
                fields=['submission', 'question_number'],
                name='uniq_iq_submission_qnum',
            ),
        ]

    def clean(self):
        super().clean()
        if not self.question_text.strip() and not self.attachment_url and not self.attachment_public_id:
            raise ValidationError('Each question must include text or an attachment.')

    def __str__(self) -> str:
        return f'Submission #{self.submission_id} Q{self.question_number}'

