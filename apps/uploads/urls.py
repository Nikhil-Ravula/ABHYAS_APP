"""URL routes for submissions, review queue, and staff direct upload."""
from django.urls import path

from .views import (
    AdminImportantQuestionGroupDeleteView,
    DirectImportantQuestionUploadView,
    DirectPaperUploadView,
    IQSubmissionListCreateView,
    IQSubmissionReviewView,
    PYQSubmissionListCreateView,
    PYQSubmissionReviewView,
    PendingSubmissionsView,
)

urlpatterns = [
    path('pyq-submissions/', PYQSubmissionListCreateView.as_view(), name='pyq-submissions'),
    path('iq-submissions/', IQSubmissionListCreateView.as_view(), name='iq-submissions'),
    path('review/pending/', PendingSubmissionsView.as_view(), name='review-pending'),
    path('review/pyq/<int:pk>/', PYQSubmissionReviewView.as_view(), name='review-pyq'),
    path('review/iq/<int:pk>/', IQSubmissionReviewView.as_view(), name='review-iq'),
    path('admin/papers/', DirectPaperUploadView.as_view(), name='admin-direct-paper-upload'),
    path(
        'admin/important-questions/',
        DirectImportantQuestionUploadView.as_view(),
        name='admin-direct-iq-upload',
    ),
    path(
        'admin/important-questions/delete-group/',
        AdminImportantQuestionGroupDeleteView.as_view(),
        name='admin-iq-group-delete',
    ),
]
