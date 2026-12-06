"""Idempotent management command to seed default Regulations and Branches."""
from django.core.management.base import BaseCommand

from apps.academics.models import Branch, Regulation

DEFAULT_REGULATIONS = [
    ('R02', 'R02 Regulation', 1),
    ('R05', 'R05 Regulation', 2),
    ('R07', 'R07 Regulation', 3),
    ('R09', 'R09 Regulation', 4),
    ('R13', 'R13 Regulation', 5),
    ('R15', 'R15 Regulation', 6),
    ('R16', 'R16 Regulation', 7),
    ('R18', 'R18 Regulation', 8),
    ('R22', 'R22 Regulation', 9),
    ('R25', 'R25 Regulation', 10),
]

DEFAULT_BRANCHES = [
    ('CSE', 'Computer Science and Engineering', 1),
    ('CSM', 'CSE (Artificial Intelligence & Machine Learning)', 2),
    ('ECE', 'Electronics and Communication Engineering', 3),
    ('EEE', 'Electrical and Electronics Engineering', 4),
    ('MECH', 'Mechanical Engineering', 5),
    ('CIVIL', 'Civil Engineering', 6),
    ('IT', 'Information Technology', 7),
    ('AI&DS', 'Artificial Intelligence & Data Science', 8),
    ('AI&ML', 'Artificial Intelligence & Machine Learning', 9),
]


class Command(BaseCommand):
    help = 'Seed baseline Regulations and Branches (idempotent).'

    def handle(self, *args, **options):
        reg_created = 0
        for code, name, order in DEFAULT_REGULATIONS:
            _, created = Regulation.objects.get_or_create(
                code=code,
                defaults={'name': name, 'display_order': order},
            )
            if created:
                reg_created += 1

        branch_created = 0
        for code, name, order in DEFAULT_BRANCHES:
            _, created = Branch.objects.get_or_create(
                code=code,
                defaults={'name': name, 'display_order': order},
            )
            if created:
                branch_created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Seeded academics: {reg_created} new regulations, {branch_created} new branches.'
            )
        )

