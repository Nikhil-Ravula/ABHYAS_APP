"""Serializers for Question Papers and Important Questions."""
from rest_framework import serializers

from .models import ImportantQuestion, Paper


class PaperSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source='subject.name', read_only=True)
    subject_code = serializers.CharField(source='subject.code', read_only=True)
    regulation_code = serializers.CharField(source='regulation.code', read_only=True)
    branch_ids = serializers.PrimaryKeyRelatedField(source='branches', many=True, read_only=True)
    branch_codes = serializers.SlugRelatedField(
        source='branches', many=True, read_only=True, slug_field='code'
    )
    uploader_name = serializers.CharField(source='effective_uploader_name', read_only=True)
    is_bookmarked = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = Paper
        fields = (
            'id',
            'subject',
            'subject_name',
            'subject_code',
            'regulation',
            'regulation_code',
            'branch_ids',
            'branch_codes',
            'year',
            'paper_type',
            'title',
            'hashtags',
            'file_url',
            'original_filename',
            'file_size',
            'file_format',
            'sha256_checksum',
            'file_uploaded_at',
            'uploader_name',
            'view_count',
            'download_count',
            'is_bookmarked',
            'created_at',
            'updated_at',
        )


class ImportantQuestionSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source='subject.name', read_only=True)
    subject_code = serializers.CharField(source='subject.code', read_only=True)
    regulation_code = serializers.CharField(source='regulation.code', read_only=True)
    branch_ids = serializers.PrimaryKeyRelatedField(source='branches', many=True, read_only=True)
    branch_codes = serializers.SlugRelatedField(
        source='branches', many=True, read_only=True, slug_field='code'
    )
    is_image = serializers.SerializerMethodField()

    class Meta:
        model = ImportantQuestion
        fields = (
            'id',
            'subject',
            'subject_name',
            'subject_code',
            'regulation',
            'regulation_code',
            'branch_ids',
            'branch_codes',
            'unit',
            'question_type',
            'question_number',
            'question_text',
            'hashtags',
            'attachment_url',
            'attachment_filename',
            'attachment_size',
            'attachment_format',
            'is_image',
            'created_at',
            'updated_at',
        )

    def get_is_image(self, obj) -> bool:
        return (obj.attachment_format or '').lower() in {'jpg', 'jpeg', 'png', 'webp', 'gif'}

