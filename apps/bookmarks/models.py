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

