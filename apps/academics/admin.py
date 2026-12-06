"""Django Admin configuration for regulations, branches, and subjects."""
from django.contrib import admin
from django.db.models import Count

from .models import Branch, Regulation, Subject


@admin.register(Regulation)
class RegulationAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'display_order', 'is_active')
    list_editable = ('display_order', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('code', 'name')
    ordering = ('display_order', 'code')


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'display_order', 'is_active')
    list_editable = ('display_order', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('code', 'name')
    ordering = ('display_order', 'code')


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'slug', 'paper_total', 'is_active', 'updated_at')
    list_filter = ('is_active', 'regulations', 'branches')
    search_fields = ('name', 'code', 'hashtags', 'slug')
    filter_horizontal = ('branches', 'regulations')
    readonly_fields = ('slug', 'created_at', 'updated_at')
    ordering = ('name',)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_paper_total=Count('papers', distinct=True))

    @admin.display(description='Papers', ordering='_paper_total')
    def paper_total(self, obj):
        return obj._paper_total

