"""URL routing for accounts authentication & profile endpoints."""
from django.urls import path

from .views import (
    AdminUserDetailView,
    AdminUserListView,
    ChangePasswordView,
    LoginView,
    LogoutView,
    ProfileView,
    RegisterView,
    ThrottledTokenRefreshView,
)

urlpatterns = [
    path('register/', RegisterView.as_view(), name='auth-register'),
    path('login/', LoginView.as_view(), name='auth-login'),
    path('token/refresh/', ThrottledTokenRefreshView.as_view(), name='auth-token-refresh'),
    path('logout/', LogoutView.as_view(), name='auth-logout'),
    path('profile/', ProfileView.as_view(), name='auth-profile'),
    path('change-password/', ChangePasswordView.as_view(), name='auth-change-password'),
    path('admin/users/', AdminUserListView.as_view(), name='auth-admin-users'),
    path('admin/users/<int:pk>/', AdminUserDetailView.as_view(), name='auth-admin-user-detail'),
]
