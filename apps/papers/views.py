"""API views for papers, search/filters, dashboard, offline sync, and important questions."""
from django.db.models import BooleanField, Exists, F, OuterRef, Q, Value
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import Subject
from apps.academics.views import filter_by_id_or_code
from apps.bookmarks.models import Bookmark, RecentPaperView, UserPaperDownload, UserSearchLog
from apps.uploads.services.validators import sanitize_filename

from .models import ImportantQuestion, Paper
from .serializers import ImportantQuestionSerializer, PaperSerializer
from .services import build_iq_pdf_bytes


def _base_papers_queryset(user):
    qs = (
        Paper.objects.filter(is_active=True)
        .select_related('subject', 'regulation', 'uploaded_by')
        .prefetch_related('branches')
    )
    if user and user.is_authenticated:
        qs = qs.annotate(
            is_bookmarked=Exists(
                Bookmark.objects.filter(user=user, paper=OuterRef('pk'))
            )
        )
    else:
        qs = qs.annotate(is_bookmarked=Value(False, output_field=BooleanField()))
    return qs


def _record_user_search(
    request,
    *,
    scope: str,
    query: str = '',
    regulation: str = '',
    branch: str = '',
    year: str = '',
    paper_type: str = '',
    unit: str = '',
    question_type: str = '',
) -> None:
    """Log meaningful user search/filter requests (excluding pagination and delta syncs)."""
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return
    if request.query_params.get('updated_after', '').strip():
        return
    page = request.query_params.get('page', '').strip()
    if page and page != '1':
        return
    if not any([query, regulation, branch, year, paper_type, unit, question_type]):
        return
    UserSearchLog.objects.create(
        user=user,
        scope=scope,
        query=query[:200],
        regulation=regulation[:32],
        branch=branch[:32],
        year=year[:16],
        paper_type=paper_type[:32],
        unit=unit[:16],
        question_type=question_type[:32],
    )


class PaperListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PaperSerializer
    filter_backends = []

    def get_queryset(self):
        qs = _base_papers_queryset(self.request.user)
        params = self.request.query_params

        subject_id = params.get('subject', '').strip()
        subject_code = params.get('subject_code', '').strip()
        regulation = params.get('regulation', '').strip()
        branch = params.get('branch', '').strip()
        year = params.get('year', '').strip()
        paper_type = params.get('paper_type', '').strip()
        search = params.get('search', '').strip()
        updated_after = params.get('updated_after', '').strip()

        if subject_id.isdigit():
            qs = qs.filter(subject_id=int(subject_id))
        if subject_code:
            qs = qs.filter(subject__code__iexact=subject_code)
        qs = filter_by_id_or_code(qs, 'regulation', regulation)
        qs = filter_by_id_or_code(qs, 'branches', branch)
        if year.isdigit():
            qs = qs.filter(year=int(year))
        if paper_type:
            qs = qs.filter(paper_type=paper_type)
        if search:
            qs = qs.filter(
                Q(subject__name__icontains=search)
                | Q(subject__code__icontains=search)
                | Q(subject__hashtags__icontains=search)
                | Q(title__icontains=search)
                | Q(hashtags__icontains=search)
            )
        if updated_after:
            dt = parse_datetime(updated_after)
            if dt is not None:
                qs = qs.filter(updated_at__gte=dt)

        _record_user_search(
            self.request,
            scope=UserSearchLog.SCOPE_PAPERS,
            query=search,
            regulation=regulation,
            branch=branch,
            year=year,
            paper_type=paper_type,
        )

        return qs.distinct().order_by('-year', '-created_at')


class PaperDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: PaperSerializer})
    def get(self, request, pk: int):
        paper = get_object_or_404(_base_papers_queryset(request.user), pk=pk)
        Paper.objects.filter(pk=paper.pk).update(view_count=F('view_count') + 1)
        RecentPaperView.objects.update_or_create(user=request.user, paper=paper)
        paper.refresh_from_db()
        # Re-annotate is_bookmarked after refresh
        paper.is_bookmarked = Bookmark.objects.filter(user=request.user, paper=paper).exists()
        return Response({'success': True, 'paper': PaperSerializer(paper).data})


class PaperTrackDownloadView(APIView):
    """Record a download event and return canonical file URL + SHA-256 checksum."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=None, responses={200: {'type': 'object'}})
    def post(self, request, pk: int):
        paper = get_object_or_404(Paper, pk=pk, is_active=True)
        Paper.objects.filter(pk=paper.pk).update(download_count=F('download_count') + 1)
        user_dl, created = UserPaperDownload.objects.get_or_create(
            user=request.user,
            paper=paper,
        )
        if not created:
            UserPaperDownload.objects.filter(pk=user_dl.pk).update(
                download_count=F('download_count') + 1,
                downloaded_at=timezone.now(),
            )
        paper.refresh_from_db(fields=['download_count'])
        return Response(
            {
                'success': True,
                'paper_id': paper.id,
                'file_url': paper.file_url,
                'original_filename': paper.original_filename,
                'file_size': paper.file_size,
                'file_format': paper.file_format,
                'sha256_checksum': paper.sha256_checksum,
                'download_count': paper.download_count,
            }
        )


class PaperYearsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: {'type': 'object'}})
    def get(self, request):
        years = list(
            Paper.objects.filter(is_active=True)
            .values_list('year', flat=True)
            .distinct()
            .order_by('-year')
        )
        return Response({'success': True, 'years': years})


class HomeDashboardView(APIView):
    """Aggregated home dashboard payload: recently added, recently viewed, and counts."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: {'type': 'object'}})
    def get(self, request):
        user = request.user
        base_qs = _base_papers_queryset(user)

        recent_qs = base_qs
        if user.preferred_branch_id:
            branch_filtered = recent_qs.filter(branches=user.preferred_branch_id)
            if branch_filtered.exists():
                recent_qs = branch_filtered
        if user.preferred_regulation_id:
            reg_filtered = recent_qs.filter(regulation_id=user.preferred_regulation_id)
            if reg_filtered.exists():
                recent_qs = reg_filtered

        recently_added = recent_qs.distinct().order_by('-created_at')[:10]

        recent_view_ids = list(
            RecentPaperView.objects.filter(user=user, paper__is_active=True)
            .order_by('-last_viewed_at')
            .values_list('paper_id', flat=True)[:10]
        )
        viewed_map = {p.id: p for p in base_qs.filter(id__in=recent_view_ids)}
        recently_viewed = [viewed_map[pid] for pid in recent_view_ids if pid in viewed_map]

        return Response(
            {
                'success': True,
                'recently_added': PaperSerializer(recently_added, many=True).data,
                'recently_viewed': PaperSerializer(recently_viewed, many=True).data,
                'counts': {
                    'papers': Paper.objects.filter(is_active=True).count(),
                    'subjects': Subject.objects.filter(is_active=True).count(),
                    'important_questions': ImportantQuestion.objects.filter(is_active=True).count(),
                    'bookmarks': Bookmark.objects.filter(user=user, paper__is_active=True).count(),
                },
            }
        )


class PaperSyncView(APIView):
    """Delta sync endpoint for Android SQLite offline catalogue."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: {'type': 'object'}})
    def get(self, request):
        updated_after_raw = request.query_params.get('updated_after', '').strip()
        updated_after = parse_datetime(updated_after_raw) if updated_after_raw else None

        active_papers = _base_papers_queryset(request.user)
        active_iqs = (
            ImportantQuestion.objects.filter(is_active=True)
            .select_related('subject', 'regulation')
            .prefetch_related('branches')
        )
        inactive_paper_qs = Paper.objects.filter(is_active=False)

        if updated_after is not None:
            active_papers = active_papers.filter(updated_at__gte=updated_after)
            active_iqs = active_iqs.filter(updated_at__gte=updated_after)
            inactive_paper_qs = inactive_paper_qs.filter(updated_at__gte=updated_after)

        return Response(
            {
                'success': True,
                'server_time': timezone.now().isoformat(),
                'papers': PaperSerializer(active_papers.order_by('-updated_at')[:500], many=True).data,
                'important_questions': ImportantQuestionSerializer(
                    active_iqs.order_by('-updated_at')[:500], many=True
                ).data,
                'deleted_paper_ids': list(inactive_paper_qs.values_list('id', flat=True)),
            }
        )


class ImportantQuestionListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ImportantQuestionSerializer
    filter_backends = []

    def get_queryset(self):
        qs = (
            ImportantQuestion.objects.filter(is_active=True)
            .select_related('subject', 'regulation')
            .prefetch_related('branches')
        )
        params = self.request.query_params

        subject_id = params.get('subject', '').strip()
        regulation = params.get('regulation', '').strip()
        branch = params.get('branch', '').strip()
        unit = params.get('unit', '').strip()
        question_type = params.get('question_type', '').strip()
        search = params.get('search', '').strip()

        if subject_id.isdigit():
            qs = qs.filter(subject_id=int(subject_id))
        qs = filter_by_id_or_code(qs, 'regulation', regulation)
        qs = filter_by_id_or_code(qs, 'branches', branch)
        if unit.isdigit():
            qs = qs.filter(unit=int(unit))
        if question_type:
            qs = qs.filter(question_type=question_type)
        if search:
            qs = qs.filter(
                Q(subject__name__icontains=search)
                | Q(subject__code__icontains=search)
                | Q(subject__hashtags__icontains=search)
                | Q(hashtags__icontains=search)
                | Q(question_text__icontains=search)
            )
        _record_user_search(
            self.request,
            scope=UserSearchLog.SCOPE_IQ,
            query=search,
            regulation=regulation,
            branch=branch,
            unit=unit,
            question_type=question_type,
        )
        return qs.distinct().order_by('subject__name', 'unit', 'question_type', 'question_number')


class ImportantQuestionPdfView(APIView):
    """Generate and download a formatted PDF for a subject's important questions."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: {'type': 'string', 'format': 'binary'}})
    def get(self, request):
        subject_param = request.query_params.get('subject', '').strip()
        if not subject_param:
            return Response(
                {'success': False, 'error': {'code': 'validation_error', 'message': 'subject is required.'}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if subject_param.isdigit():
            subject = get_object_or_404(Subject, pk=int(subject_param), is_active=True)
        else:
            subject = Subject.objects.filter(
                Q(name__iexact=subject_param) | Q(code__iexact=subject_param),
                is_active=True,
            ).first()
            if subject is None:
                return Response(
                    {'success': False, 'error': {'code': 'not_found', 'message': 'Subject not found.'}},
                    status=status.HTTP_404_NOT_FOUND,
                )

        iqs = ImportantQuestion.objects.filter(subject=subject, is_active=True).select_related('regulation')
        regulation = request.query_params.get('regulation', '').strip()
        unit = request.query_params.get('unit', '').strip()
        question_type = request.query_params.get('question_type', '').strip()

        if regulation:
            iqs = filter_by_id_or_code(iqs, 'regulation', regulation)
        if unit.isdigit():
            iqs = iqs.filter(unit=int(unit))
        if question_type:
            iqs = iqs.filter(question_type=question_type)

        iqs = iqs.order_by('unit', 'question_type', 'question_number')
        if not iqs.exists():
            return Response(
                {'success': False, 'error': {'code': 'not_found', 'message': 'No important questions found.'}},
                status=status.HTTP_404_NOT_FOUND,
            )

        pdf_bytes = build_iq_pdf_bytes(
            subject_name=subject.name,
            questions=iqs,
            regulation_label=regulation or 'All',
            unit_label=unit or 'All',
            type_label=question_type or 'All',
        )
        safe_pdf_name = sanitize_filename(f'{subject.name}_IQ.pdf', default_name='important_questions.pdf')
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{safe_pdf_name}"'
        return response

