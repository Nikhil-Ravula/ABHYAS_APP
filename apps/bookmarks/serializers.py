"""Serializers for user bookmarks."""
from rest_framework import serializers

from apps.papers.models import Paper
from apps.papers.serializers import PaperSerializer

from .models import Bookmark


class BookmarkSerializer(serializers.ModelSerializer):
    paper_detail = PaperSerializer(source='paper', read_only=True)

    class Meta:
        model = Bookmark
        fields = ('id', 'paper', 'paper_detail', 'created_at')
        read_only_fields = ('id', 'created_at')


class BookmarkCreateSerializer(serializers.Serializer):
    paper_id = serializers.IntegerField()

    def validate_paper_id(self, value: int) -> int:
        if not Paper.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError('Paper not found.')
        return value

