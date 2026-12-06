"""Authentication and user profile views."""
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.bookmarks.models import Bookmark, RecentPaperView, UserPaperDownload, UserSearchLog
from apps.core.permissions import IsSuperuser
from apps.uploads.models import IQSubmission, PYQSubmission

from .serializers import (
    AdminUserSummarySerializer,
    ChangePasswordSerializer,
    LoginSerializer,
    LogoutSerializer,
    RegisterSerializer,
    UserProfileSerializer,
)

User = get_user_model()


def _auth_payload(user) -> dict:
    refresh = RefreshToken.for_user(user)
    return {
        'success': True,
        'tokens': {
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        },
        'user': UserProfileSerializer(user).data,
    }


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'auth'

    @extend_schema(request=RegisterSerializer, responses={201: UserProfileSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(_auth_payload(user), status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'auth'

    @extend_schema(request=LoginSerializer, responses={200: UserProfileSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        return Response(_auth_payload(user), status=status.HTTP_200_OK)


class ThrottledTokenRefreshView(TokenRefreshView):
    throttle_scope = 'auth'


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=LogoutSerializer, responses={200: {'type': 'object'}})
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'success': True, 'detail': 'Logged out.'}, status=status.HTTP_200_OK)


class ProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: UserProfileSerializer})
    def get(self, request):
        return Response({'success': True, 'user': UserProfileSerializer(request.user).data})

    @extend_schema(request=UserProfileSerializer, responses={200: UserProfileSerializer})
    def patch(self, request):
        serializer = UserProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'success': True, 'user': serializer.data})


class ChangePasswordView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = 'auth'

    @extend_schema(request=ChangePasswordSerializer, responses={200: {'type': 'object'}})
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'success': True, 'detail': 'Password updated successfully.'})


def _annotated_admin_users_queryset():
    return (
        User.objects.select_related('preferred_branch', 'preferred_regulation')
        .annotate(
            searches_count=Count('search_logs', distinct=True),
            downloads_count=Count('paper_downloads', distinct=True),
            views_count=Count('recent_paper_views', distinct=True),
            bookmarks_count=Count('bookmarks', distinct=True),
            pyq_submissions_count=Count('pyq_submissions', distinct=True),
            iq_submissions_count=Count('iq_submissions', distinct=True),
        )
        .order_by('-date_joined')
    )


class AdminUserListView(APIView):
    """Superuser-only directory of registered users with search/download activity counts."""

    permission_classes = [IsSuperuser]

    @extend_schema(operation_id='auth_admin_users_list', responses={200: {'type': 'object'}})
    def get(self, request):
        qs = _annotated_admin_users_queryset()
        search = request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(
                Q(username__icontains=search)
                | Q(email__icontains=search)
                | Q(full_name__icontains=search)
            )
        total_users = User.objects.count()
        users = list(qs[:200])
        return Response(
            {
                'success': True,
                'total_users': total_users,
                'filtered_count': qs.count() if search else total_users,
                'users': AdminUserSummarySerializer(users, many=True).data,
            }
        )


class AdminUserDetailView(APIView):
    """Superuser-only detailed activity view for a specific user (searches & downloads)."""

    permission_classes = [IsSuperuser]

    @extend_schema(operation_id='auth_admin_users_detail', responses={200: {'type': 'object'}})
    def get(self, request, pk: int):
        target_user = get_object_or_404(_annotated_admin_users_queryset(), pk=pk)

        searches = [
            {
                'id': item.id,
                'scope': item.scope,
                'query': item.query,
                'regulation': item.regulation,
                'branch': item.branch,
                'year': item.year,
                'paper_type': item.paper_type,
                'unit': item.unit,
                'question_type': item.question_type,
                'created_at': item.created_at.isoformat(),
            }
            for item in UserSearchLog.objects.filter(user=target_user).order_by('-created_at')[:50]
        ]

        downloads = [
            {
                'paper_id': item.paper_id,
                'subject_name': item.paper.subject.name,
                'subject_code': item.paper.subject.code,
                'regulation_code': item.paper.regulation.code,
                'year': item.paper.year,
                'paper_type': item.paper.paper_type,
                'title': item.paper.title,
                'download_count': item.download_count,
                'downloaded_at': item.downloaded_at.isoformat(),
            }
            for item in UserPaperDownload.objects.filter(user=target_user)
            .select_related('paper__subject', 'paper__regulation')
            .order_by('-downloaded_at')[:50]
        ]

        views = [
            {
                'paper_id': item.paper_id,
                'subject_name': item.paper.subject.name,
                'subject_code': item.paper.subject.code,
                'regulation_code': item.paper.regulation.code,
                'year': item.paper.year,
                'last_viewed_at': item.last_viewed_at.isoformat(),
            }
            for item in RecentPaperView.objects.filter(user=target_user)
            .select_related('paper__subject', 'paper__regulation')
            .order_by('-last_viewed_at')[:20]
        ]

        bookmarks = [
            {
                'paper_id': item.paper_id,
                'subject_name': item.paper.subject.name,
                'subject_code': item.paper.subject.code,
                'regulation_code': item.paper.regulation.code,
                'year': item.paper.year,
                'created_at': item.created_at.isoformat(),
            }
            for item in Bookmark.objects.filter(user=target_user)
            .select_related('paper__subject', 'paper__regulation')
            .order_by('-created_at')[:20]
        ]

        pyq_subs = [
            {
                'id': sub.id,
                'kind': 'pyq',
                'subject_name': sub.subject_name,
                'status': sub.status,
                'created_at': sub.created_at.isoformat(),
            }
            for sub in PYQSubmission.objects.filter(submitter=target_user).order_by('-created_at')[:20]
        ]
        iq_subs = [
            {
                'id': sub.id,
                'kind': 'iq',
                'subject_name': sub.subject_name,
                'status': sub.status,
                'created_at': sub.created_at.isoformat(),
            }
            for sub in IQSubmission.objects.filter(submitter=target_user).order_by('-created_at')[:20]
        ]
        submissions = sorted(pyq_subs + iq_subs, key=lambda x: x['created_at'], reverse=True)[:20]

        return Response(
            {
                'success': True,
                'user': AdminUserSummarySerializer(target_user).data,
                'recent_searches': searches,
                'downloaded_papers': downloads,
                'recent_views': views,
                'bookmarks': bookmarks,
                'submissions': submissions,
            }
        )

