"""API views for regulations, branches, subjects, and offline catalog sync."""
from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Branch, Regulation, Subject
from .serializers import BranchSerializer, RegulationSerializer, SubjectSerializer


def filter_by_id_or_code(queryset, field_name: str, raw_value: str):
    """Filter a queryset on an FK/M2M relation by numeric ID or case-insensitive code."""
    value = (raw_value or '').strip()
    if not value:
        return queryset
    if value.isdigit():
        return queryset.filter(**{f'{field_name}__id': int(value)})
    return queryset.filter(**{f'{field_name}__code__iexact': value})


def annotated_active_subjects():
    return (
        Subject.objects.filter(is_active=True)
        .prefetch_related('branches', 'regulations')
        .annotate(
            paper_count=Count('papers', filter=Q(papers__is_active=True), distinct=True),
            iq_count=Count(
                'important_questions',
                filter=Q(important_questions__is_active=True),
                distinct=True,
            ),
        )
        .order_by('name')
    )


class RegulationListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = RegulationSerializer
    pagination_class = None

    def get_queryset(self):
        return Regulation.objects.filter(is_active=True).order_by('display_order', 'code')

    def list(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_queryset(), many=True)
        return Response({'success': True, 'results': serializer.data})


class BranchListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = BranchSerializer
    pagination_class = None

    def get_queryset(self):
        return Branch.objects.filter(is_active=True).order_by('display_order', 'code')

    def list(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_queryset(), many=True)
        return Response({'success': True, 'results': serializer.data})


class SubjectListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = SubjectSerializer
    filter_backends = []

    def get_queryset(self):
        qs = annotated_active_subjects()
        branch = self.request.query_params.get('branch', '')
        regulation = self.request.query_params.get('regulation', '')
        search = self.request.query_params.get('search', '').strip()

        qs = filter_by_id_or_code(qs, 'branches', branch)
        qs = filter_by_id_or_code(qs, 'regulations', regulation)

        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(code__icontains=search)
                | Q(hashtags__icontains=search)
            )
        return qs.distinct()


class SubjectDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = SubjectSerializer

    def get_queryset(self):
        return annotated_active_subjects()

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        return Response({'success': True, 'subject': self.get_serializer(instance).data})


class CatalogSyncView(APIView):
    """Bootstrap endpoint returning active regulations, branches, and subjects for offline SQLite."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(summary='Full academics catalog for offline sync', responses={200: {'type': 'object'}})
    def get(self, request):
        regulations = Regulation.objects.filter(is_active=True).order_by('display_order', 'code')
        branches = Branch.objects.filter(is_active=True).order_by('display_order', 'code')
        subjects = annotated_active_subjects()
        return Response(
            {
                'success': True,
                'server_time': timezone.now().isoformat(),
                'regulations': RegulationSerializer(regulations, many=True).data,
                'branches': BranchSerializer(branches, many=True).data,
                'subjects': SubjectSerializer(subjects, many=True).data,
            }
        )

