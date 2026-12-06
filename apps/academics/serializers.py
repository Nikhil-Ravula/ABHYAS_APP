"""Serializers for academic regulations, branches, and subjects."""
from rest_framework import serializers

from .models import Branch, Regulation, Subject


class RegulationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Regulation
        fields = ('id', 'code', 'name', 'display_order')


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ('id', 'code', 'name', 'display_order')


class SubjectSerializer(serializers.ModelSerializer):
    branch_ids = serializers.PrimaryKeyRelatedField(source='branches', many=True, read_only=True)
    branch_codes = serializers.SlugRelatedField(
        source='branches', many=True, read_only=True, slug_field='code'
    )
    regulation_ids = serializers.PrimaryKeyRelatedField(
        source='regulations', many=True, read_only=True
    )
    regulation_codes = serializers.SlugRelatedField(
        source='regulations', many=True, read_only=True, slug_field='code'
    )
    paper_count = serializers.IntegerField(read_only=True, default=0)
    iq_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Subject
        fields = (
            'id',
            'name',
            'code',
            'slug',
            'hashtags',
            'branch_ids',
            'branch_codes',
            'regulation_ids',
            'regulation_codes',
            'paper_count',
            'iq_count',
            'updated_at',
        )

