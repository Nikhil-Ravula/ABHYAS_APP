"""Django Admin configuration for bookmarks and recent paper views."""
from django.contrib import admin

from .models import Bookmark, RecentPaperView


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

