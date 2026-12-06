"""URL routes for papers, dashboard, sync, and important questions."""
from django.urls import path

from .views import (
    HomeDashboardView,
    ImportantQuestionListView,
    ImportantQuestionPdfView,
    PaperDetailView,
    PaperListView,
    PaperSyncView,
    PaperTrackDownloadView,
    PaperYearsView,
)

urlpatterns = [
    path('', PaperListView.as_view(), name='papers-list'),
    path('<int:pk>/', PaperDetailView.as_view(), name='papers-detail'),
    path('<int:pk>/track-download/', PaperTrackDownloadView.as_view(), name='papers-track-download'),
    path('years/', PaperYearsView.as_view(), name='papers-years'),
    path('dashboard/', HomeDashboardView.as_view(), name='papers-dashboard'),
    path('sync/', PaperSyncView.as_view(), name='papers-sync'),
    path('important-questions/', ImportantQuestionListView.as_view(), name='iq-list'),
    path('important-questions/pdf/', ImportantQuestionPdfView.as_view(), name='iq-pdf'),
]
