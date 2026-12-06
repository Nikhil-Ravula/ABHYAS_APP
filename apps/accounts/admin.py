"""Django Admin configuration for ABHYAS user accounts."""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = (
        'username',
        'email',
        'full_name',
        'preferred_branch',
        'preferred_regulation',
        'is_staff',
        'is_superuser',
        'is_active',
    )
    list_filter = ('is_staff', 'is_superuser', 'is_active', 'preferred_branch', 'preferred_regulation')
    search_fields = ('username', 'email', 'full_name')
    ordering = ('-date_joined',)

    fieldsets = BaseUserAdmin.fieldsets + (
        (
            'Academic Preferences',
            {
                'fields': ('full_name', 'preferred_branch', 'preferred_regulation'),
            },
        ),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        (
            'Profile & Academic Preferences',
            {
                'fields': ('email', 'full_name', 'preferred_branch', 'preferred_regulation'),
            },
        ),
    )

