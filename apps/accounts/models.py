"""User account models for ABHYAS."""
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Independent ABHYAS user account with optional academic preferences."""

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    preferred_branch = models.ForeignKey(
        'academics.Branch',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='preferred_by_users',
    )
    preferred_regulation = models.ForeignKey(
        'academics.Regulation',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='preferred_by_users',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_joined']
        indexes = [
            models.Index(fields=['email']),
        ]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def display_label(self) -> str:
        return self.full_name.strip() or self.get_full_name().strip() or self.username

    def __str__(self) -> str:
        return self.username

