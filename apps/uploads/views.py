"""API views for student PYQ/IQ submissions, admin review queue, and direct staff uploads."""
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsStaffOrSuperuser, IsSuperuser
from apps.papers.serializers import ImportantQuestionSerializer, PaperSerializer
from apps.uploads.models import IQSubmission, PYQSubmission, SubmissionStatus
from apps.uploads.services.review_service import review_iq_submission, review_pyq_submission

from .serializers import (
    DirectImportantQuestionUploadSerializer,
    DirectPaperUploadSerializer,
    IQSubmissionCreateSerializer,
    IQSubmissionSerializer,
    PYQSubmissionCreateSerializer,
    PYQSubmissionSerializer,
    ReviewDecisionSerializer,
)


class PYQSubmissionListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    serializer_class = PYQSubmissionSerializer

    def get_throttles(self):
        if self.request.method == 'POST':
            self.throttle_scope = 'uploads'
        return super().get_throttles()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return PYQSubmission.objects.none()
        return (
            PYQSubmission.objects.filter(submitter=self.request.user)
            .select_related('submitter', 'subject', 'regulation')
            .prefetch_related('branches')
            .order_by('-created_at')
        )

    @extend_schema(request=PYQSubmissionCreateSerializer, responses={201: PYQSubmissionSerializer})
    def create(self, request, *args, **kwargs):
        serializer = PYQSubmissionCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        submission = serializer.save()
        return Response(
            {'success': True, 'submission': PYQSubmissionSerializer(submission).data},
            status=status.HTTP_201_CREATED,
        )


class IQSubmissionListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    serializer_class = IQSubmissionSerializer

    def get_throttles(self):
        if self.request.method == 'POST':
            self.throttle_scope = 'uploads'
        return super().get_throttles()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return IQSubmission.objects.none()
        return (
            IQSubmission.objects.filter(submitter=self.request.user)
            .select_related('submitter', 'subject', 'regulation')
            .prefetch_related('branches', 'questions')
            .order_by('-created_at')
        )

    @extend_schema(request=IQSubmissionCreateSerializer, responses={201: IQSubmissionSerializer})
    def create(self, request, *args, **kwargs):
        serializer = IQSubmissionCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        submission = serializer.save()
        return Response(
            {'success': True, 'submission': IQSubmissionSerializer(submission).data},
            status=status.HTTP_201_CREATED,
        )


class PendingSubmissionsView(APIView):
    """Superuser-only endpoint listing pending student PYQ and IQ submissions."""

    permission_classes = [IsSuperuser]

    @extend_schema(responses={200: {'type': 'object'}})
    def get(self, request):
        pending_pyqs = (
            PYQSubmission.objects.filter(status=SubmissionStatus.PENDING)
            .select_related('submitter', 'subject', 'regulation')
            .prefetch_related('branches')
            .order_by('created_at')
        )
        pending_iqs = (
            IQSubmission.objects.filter(status=SubmissionStatus.PENDING)
            .select_related('submitter', 'subject', 'regulation')
            .prefetch_related('branches', 'questions')
            .order_by('created_at')
        )
        return Response(
            {
                'success': True,
                'pyq_submissions': PYQSubmissionSerializer(pending_pyqs, many=True).data,
                'iq_submissions': IQSubmissionSerializer(pending_iqs, many=True).data,
            }
        )


class PYQSubmissionReviewView(APIView):
    """Superuser-only endpoint to accept or reject a PYQ submission."""

    permission_classes = [IsSuperuser]

    @extend_schema(request=ReviewDecisionSerializer, responses={200: PYQSubmissionSerializer})
    def post(self, request, pk: int):
        submission = get_object_or_404(PYQSubmission, pk=pk)
        serializer = ReviewDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = review_pyq_submission(
            submission=submission,
            action=serializer.validated_data['action'],
            reviewer=request.user,
            review_note=serializer.validated_data.get('review_note', ''),
        )
        return Response({'success': True, 'submission': PYQSubmissionSerializer(updated).data})


class IQSubmissionReviewView(APIView):
    """Superuser-only endpoint to accept or reject an IQ submission."""

    permission_classes = [IsSuperuser]

    @extend_schema(request=ReviewDecisionSerializer, responses={200: IQSubmissionSerializer})
    def post(self, request, pk: int):
        submission = get_object_or_404(IQSubmission, pk=pk)
        serializer = ReviewDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = review_iq_submission(
            submission=submission,
            action=serializer.validated_data['action'],
            reviewer=request.user,
            review_note=serializer.validated_data.get('review_note', ''),
        )
        return Response({'success': True, 'submission': IQSubmissionSerializer(updated).data})


class DirectPaperUploadView(APIView):
    """Staff/Superuser direct PYQ upload & immediate publishing endpoint."""

    permission_classes = [IsStaffOrSuperuser]
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = 'uploads'

    @extend_schema(request=DirectPaperUploadSerializer, responses={201: PaperSerializer})
    def post(self, request):
        serializer = DirectPaperUploadSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        paper = serializer.save()
        return Response(
            {'success': True, 'paper': PaperSerializer(paper).data},
            status=status.HTTP_201_CREATED,
        )


class DirectImportantQuestionUploadView(APIView):
    """Staff/Superuser direct Important Questions upload & publishing endpoint."""

    permission_classes = [IsStaffOrSuperuser]
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = 'uploads'

    @extend_schema(request=DirectImportantQuestionUploadSerializer, responses={201: {'type': 'object'}})
    def post(self, request):
        serializer = DirectImportantQuestionUploadSerializer(
            data=request.data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        items = serializer.save()
        return Response(
            {
                'success': True,
                'important_questions': ImportantQuestionSerializer(items, many=True).data,
            },
            status=status.HTTP_201_CREATED,
        )

