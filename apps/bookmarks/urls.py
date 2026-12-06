"""URL routing for user bookmarks."""
from django.urls import path

from .views import BookmarkDeleteView, BookmarkListCreateView

urlpatterns = [
    path('', BookmarkListCreateView.as_view(), name='bookmarks-list-create'),
    path('<int:paper_id>/', BookmarkDeleteView.as_view(), name='bookmarks-delete'),
]
