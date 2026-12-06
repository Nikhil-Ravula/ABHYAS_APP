"""Question paper and important question models."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.academics.models import Branch, Regulation, Subject


class Paper(models.Model):
    """Published Previous Year Question Paper stored on Cloudinary."""

    PAPER_TYPES = (
        ('regular', 'Regular'),
        ('supply', 'Supply'),
        ('mid', 'Mid'),
    )

    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name='papers',
    )
    regulation = models.ForeignKey(
        Regulation,
        on_delete=models.PROTECT,
        related_name='papers',
    )
    branches = models.ManyToManyField(
        Branch,
        related_name='papers',
        blank=True,
    )
    year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1990), MaxValueValidator(2100)],
        db_index=True,
    )
    paper_type = models.CharField(max_length=16, choices=PAPER_TYPES, db_index=True)
    title = models.CharField(max_length=220, blank=True)
    hashtags = models.CharField(max_length=500, blank=True)

    # Cloudinary PDF metadata
    cloudinary_public_id = models.CharField(
        max_length=191,
        unique=True,
        null=True,
        blank=True,
    )
    cloudinary_resource_type = models.CharField(max_length=20, default='raw')
    file_url = models.URLField(max_length=500, blank=True)
    original_filename = models.CharField(max_length=255, blank=True)
    file_size = models.PositiveBigIntegerField(default=0)
    file_format = models.CharField(max_length=20, default='pdf')
    sha256_checksum = models.CharField(max_length=64, blank=True, db_index=True)
    file_uploaded_at = models.DateTimeField(null=True, blank=True)

    # Attribution & status
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='uploaded_papers',
    )
    display_name = models.CharField(max_length=150, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    view_count = models.PositiveIntegerField(default=0)
    download_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ['-year', '-created_at']
        indexes = [
            models.Index(fields=['subject', 'regulation', 'year', 'paper_type']),
            models.Index(fields=['is_active', 'updated_at']),
        ]

    @property
    def effective_uploader_name(self) -> str:
        if self.display_name.strip():
            return self.display_name.strip()
        if self.uploaded_by:
            return self.uploaded_by.display_label
        return 'ABHYAS'

    def __str__(self) -> str:
        return f'{self.subject.name} ({self.regulation.code}, {self.year}, {self.paper_type})'


class ImportantQuestion(models.Model):
    """Published unit-wise Important Question entry."""

    QUESTION_TYPES = (
        ('short', 'Short Answer'),
        ('long', 'Long Answer'),
    )

    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name='important_questions',
    )
    regulation = models.ForeignKey(
        Regulation,
        on_delete=models.PROTECT,
        related_name='important_questions',
    )
    branches = models.ManyToManyField(
        Branch,
        related_name='important_questions',
        blank=True,
    )
    unit = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        db_index=True,
    )
    question_type = models.CharField(max_length=10, choices=QUESTION_TYPES, db_index=True)
    question_number = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    question_text = models.TextField(blank=True)
    hashtags = models.CharField(max_length=500, blank=True)

    # Optional Cloudinary attachment (image or PDF)
    attachment_public_id = models.CharField(max_length=191, blank=True)
    attachment_resource_type = models.CharField(max_length=20, blank=True)
    attachment_url = models.URLField(max_length=500, blank=True)
    attachment_filename = models.CharField(max_length=255, blank=True)
    attachment_size = models.PositiveBigIntegerField(default=0)
    attachment_format = models.CharField(max_length=20, blank=True)

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='uploaded_iqs',
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ['subject', 'regulation', 'unit', 'question_type', 'question_number']
        constraints = [
            models.UniqueConstraint(
                fields=['subject', 'regulation', 'unit', 'question_type', 'question_number'],
                name='uniq_iq_subject_reg_unit_type_num',
            ),
        ]
        indexes = [
            models.Index(fields=['subject', 'regulation', 'unit', 'question_type']),
            models.Index(fields=['is_active', 'updated_at']),
        ]

    def clean(self):
        super().clean()
        if not self.question_text.strip() and not self.attachment_url and not self.attachment_public_id:
            raise ValidationError('Either question text or an attachment is required.')

    def __str__(self) -> str:
        return f'{self.subject.name} ({self.regulation.code}) U{self.unit} {self.question_type} Q{self.question_number}'

