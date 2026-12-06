"""API views for listing, adding, and removing user bookmarks."""
from django.db.models import Value, BooleanField
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.papers.models import Paper
from apps.papers.serializers import PaperSerializer

from .models import Bookmark
from .serializers import BookmarkCreateSerializer, BookmarkSerializer


class BookmarkListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = BookmarkSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Bookmark.objects.none()
        return (
            Bookmark.objects.filter(user=self.request.user, paper__is_active=True)
            .select_related('paper', 'paper__subject', 'paper__regulation', 'paper__uploaded_by')
            .prefetch_related('paper__branches')
            .order_by('-created_at')
        )

    @extend_schema(request=BookmarkCreateSerializer, responses={201: BookmarkSerializer})
    def create(self, request, *args, **kwargs):
        serializer = BookmarkCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        paper = get_object_or_404(
            Paper.objects.select_related('subject', 'regulation', 'uploaded_by').prefetch_related('branches'),
            pk=serializer.validated_data['paper_id'],
            is_active=True,
        )
        bookmark, created = Bookmark.objects.get_or_create(user=request.user, paper=paper)
        paper.is_bookmarked = True
        return Response(
            {
                'success': True,
                'created': created,
                'bookmark': {
                    'id': bookmark.id,
                    'paper': paper.id,
                    'paper_detail': PaperSerializer(paper).data,
                    'created_at': bookmark.created_at,
                },
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class BookmarkDeleteView(APIView):
    """Delete a bookmark belonging to the authenticated user by paper_id."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: {'type': 'object'}})
    def delete(self, request, paper_id: int):
        bookmark = get_object_or_404(Bookmark, user=request.user, paper_id=paper_id)
        bookmark.delete()
        return Response({'success': True, 'detail': 'Bookmark removed.'}, status=status.HTTP_200_OK)

