"""Core application configuration models (About Us & Contact Us)."""
from django.db import models

DEFAULT_ABOUT_US = (
    'ABHYAS — Learn • Prepare • Excel.\n\n'
    'ABHYAS helps JNTU students access Previous Year Question Papers (PYQs) '
    'and curated unit-wise Important Questions cleanly, online and offline.'
)
DEFAULT_CONTACT_US = 'Contact details have not been updated by the admin yet.'


class AppInfo(models.Model):
    """Singleton record storing admin-editable About Us and Contact Us information."""

    about_us = models.TextField(blank=True, default=DEFAULT_ABOUT_US)
    contact_us = models.TextField(blank=True, default=DEFAULT_CONTACT_US)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'App Information'
        verbose_name_plural = 'App Information'

    @classmethod
    def get_solo(cls) -> 'AppInfo':
        obj, _ = cls.objects.get_or_create(
            pk=1,
            defaults={
                'about_us': DEFAULT_ABOUT_US,
                'contact_us': DEFAULT_CONTACT_US,
            },
        )
        return obj

    def __str__(self) -> str:
        return 'ABHYAS App Information'

