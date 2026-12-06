"""Admin site branding configuration."""
from django.contrib import admin

from .models import AppInfo

admin.site.site_header = 'ABHYAS Administration'
admin.site.site_title = 'ABHYAS Admin'
admin.site.index_title = 'Content & Submission Management'


@admin.register(AppInfo)
class AppInfoAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'latest_version', 'force_update', 'updated_at')
    readonly_fields = ('updated_at',)

