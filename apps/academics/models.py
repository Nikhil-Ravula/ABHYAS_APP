"""Academic catalog models: Regulation, Branch, and Subject."""
from django.db import models
from django.utils.text import slugify


class Regulation(models.Model):
    """Curriculum regulation (e.g., R18, R22, R25)."""

    code = models.CharField(max_length=16, unique=True)
    name = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'code']

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        if not self.name:
            self.name = f'{self.code} Regulation'
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.code


class Branch(models.Model):
    """Engineering/academic branch (e.g., CSE, ECE, MECH)."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True, db_index=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'code']
        verbose_name_plural = 'Branches'

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.code


class Subject(models.Model):
    """Normalized academic subject mapped to branches and regulations."""

    name = models.CharField(max_length=180, db_index=True)
    code = models.CharField(max_length=32, blank=True, db_index=True)
    slug = models.SlugField(max_length=191, unique=True, blank=True)
    branches = models.ManyToManyField(Branch, related_name='subjects', blank=True)
    regulations = models.ManyToManyField(Regulation, related_name='subjects', blank=True)
    hashtags = models.CharField(
        max_length=500,
        blank=True,
        help_text='Comma-separated search aliases (e.g. cn, computer networks)',
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['is_active', 'name']),
            models.Index(fields=['code']),
        ]

    def save(self, *args, **kwargs):
        self.name = ' '.join(self.name.split())
        self.code = self.code.strip().upper()
        if not self.slug:
            base = slugify(f'{self.name}-{self.code}' if self.code else self.name)[:180]
            if not base:
                base = 'subject'
            candidate = base
            counter = 1
            while Subject.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                suffix = f'-{counter}'
                candidate = f'{base[:191 - len(suffix)]}{suffix}'
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f'{self.name} ({self.code})' if self.code else self.name

