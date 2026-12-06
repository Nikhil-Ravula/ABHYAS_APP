"""URL routes for academics endpoints."""
from django.urls import path

from .views import (
    BranchListView,
    CatalogSyncView,
    RegulationListView,
    SubjectDetailView,
    SubjectListView,
)

urlpatterns = [
    path('regulations/', RegulationListView.as_view(), name='academics-regulations'),
    path('branches/', BranchListView.as_view(), name='academics-branches'),
    path('subjects/', SubjectListView.as_view(), name='academics-subjects'),
    path('subjects/<int:pk>/', SubjectDetailView.as_view(), name='academics-subject-detail'),
    path('catalog/', CatalogSyncView.as_view(), name='academics-catalog'),
]
