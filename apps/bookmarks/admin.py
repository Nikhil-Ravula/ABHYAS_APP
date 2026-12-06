"""Django Admin configuration for bookmarks and recent paper views."""
from django.contrib import admin

from .models import Bookmark, RecentPaperView, UserPaperDownload, UserSearchLog


@admin.register(Bookmark)
class BookmarkAdmin(admin.ModelAdmin):
    list_display = ('user', 'paper', 'created_at')
    search_fields = ('user__username', 'paper__subject__name')
    readonly_fields = ('created_at',)


@admin.register(RecentPaperView)
class RecentPaperViewAdmin(admin.ModelAdmin):
    list_display = ('user', 'paper', 'last_viewed_at')
    search_fields = ('user__username', 'paper__subject__name')
    readonly_fields = ('last_viewed_at',)


@admin.register(UserPaperDownload)
class UserPaperDownloadAdmin(admin.ModelAdmin):
    list_display = ('user', 'paper', 'download_count', 'downloaded_at')
    search_fields = ('user__username', 'paper__subject__name')
    readonly_fields = ('downloaded_at',)


@admin.register(UserSearchLog)
class UserSearchLogAdmin(admin.ModelAdmin):
    list_display = ('user', 'scope', 'query', 'regulation', 'branch', 'year', 'created_at')
    list_filter = ('scope', 'regulation', 'branch')
    search_fields = ('user__username', 'query')
    readonly_fields = ('created_at',)

