"""User bookmarks and recently viewed paper tracking."""
from django.conf import settings
from django.db import models

from apps.papers.models import Paper


class Bookmark(models.Model):
    """A student's saved/bookmarked question paper."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='bookmarks',
    )
    paper = models.ForeignKey(
        Paper,
        on_delete=models.CASCADE,
        related_name='bookmarked_by',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'paper'],
                name='uniq_user_paper_bookmark',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'created_at']),
        ]

    def __str__(self) -> str:
        return f'{self.user.username} bookmarked Paper #{self.paper_id}'


class RecentPaperView(models.Model):
    """Tracks up to one latest view timestamp per (user, paper) for Home dashboard."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='recent_paper_views',
    )
    paper = models.ForeignKey(
        Paper,
        on_delete=models.CASCADE,
        related_name='recent_views',
    )
    last_viewed_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ['-last_viewed_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'paper'],
                name='uniq_user_paper_recent_view',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'last_viewed_at']),
        ]

    def __str__(self) -> str:
        return f'{self.user.username} viewed Paper #{self.paper_id}'


class UserPaperDownload(models.Model):
    """Tracks per-user downloaded question papers and download counts."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='paper_downloads',
    )
    paper = models.ForeignKey(
        Paper,
        on_delete=models.CASCADE,
        related_name='user_downloads',
    )
    download_count = models.PositiveIntegerField(default=1)
    downloaded_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ['-downloaded_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'paper'],
                name='uniq_user_paper_download',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'downloaded_at']),
        ]

    def __str__(self) -> str:
        return f'{self.user.username} downloaded Paper #{self.paper_id}'


class UserSearchLog(models.Model):
    """Records per-user search queries and active filters for Admin analytics."""

    SCOPE_PAPERS = 'papers'
    SCOPE_IQ = 'important_questions'
    SCOPES = (
        (SCOPE_PAPERS, 'Papers'),
        (SCOPE_IQ, 'Important Questions'),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='search_logs',
    )
    scope = models.CharField(max_length=32, choices=SCOPES, default=SCOPE_PAPERS)
    query = models.CharField(max_length=200, blank=True, default='')
    regulation = models.CharField(max_length=32, blank=True, default='')
    branch = models.CharField(max_length=32, blank=True, default='')
    year = models.CharField(max_length=16, blank=True, default='')
    paper_type = models.CharField(max_length=32, blank=True, default='')
    unit = models.CharField(max_length=16, blank=True, default='')
    question_type = models.CharField(max_length=32, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'created_at']),
        ]

    def __str__(self) -> str:
        label = self.query or f'[{self.scope} filters]'
        return f'{self.user.username}: {label}'

