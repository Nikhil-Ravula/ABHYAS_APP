"""Phase 4 database architecture tests: models, constraints, indexes, and seed command."""
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from apps.academics.models import Branch, Regulation, Subject
from apps.bookmarks.models import Bookmark, RecentPaperView
from apps.papers.models import ImportantQuestion, Paper
from apps.uploads.models import IQSubmission, IQSubmissionQuestion, PYQSubmission

User = get_user_model()


class DatabaseSetupTests(TestCase):
    def test_sqlite_wal_and_foreign_keys_enabled(self):
        if connection.vendor == 'sqlite':
            with connection.cursor() as cursor:
                cursor.execute('PRAGMA journal_mode;')
                mode = cursor.fetchone()[0]
                cursor.execute('PRAGMA foreign_keys;')
                fk = cursor.fetchone()[0]
            self.assertIn(mode.lower(), ('wal', 'memory'))
            self.assertEqual(fk, 1)

    def test_seed_academics_is_idempotent(self):
        out1 = StringIO()
        call_command('seed_academics', stdout=out1)
        self.assertEqual(Regulation.objects.count(), 10)
        self.assertEqual(Branch.objects.count(), 9)

        out2 = StringIO()
        call_command('seed_academics', stdout=out2)
        self.assertIn('0 new regulations, 0 new branches', out2.getvalue())


class AcademicAndPaperModelTests(TestCase):
    def setUp(self):
        self.reg = Regulation.objects.create(code='r22')
        self.branch_cse = Branch.objects.create(code='cse', name='Computer Science')
        self.branch_ece = Branch.objects.create(code='ece', name='Electronics')
        self.subject = Subject.objects.create(
            name='Computer Networks',
            code='cs501pc',
            hashtags='cn,networks',
        )
        self.subject.branches.add(self.branch_cse)
        self.subject.regulations.add(self.reg)
        self.user = User.objects.create_user(
            username='student1',
            email='Student1@Example.COM',
            password='StrongPassword123!',
            full_name='Student One',
            preferred_branch=self.branch_cse,
            preferred_regulation=self.reg,
        )

    def test_user_email_normalized_and_unique(self):
        self.assertEqual(self.user.email, 'student1@example.com')
        with self.assertRaises(IntegrityError):
            User.objects.create_user(
                username='student2',
                email='student1@example.com',
                password='StrongPassword123!',
            )

    def test_subject_slug_collision_handled(self):
        dup = Subject.objects.create(name='Computer Networks', code='cs501pc')
        self.assertNotEqual(self.subject.slug, dup.slug)

    def test_paper_unique_cloudinary_id_and_protect(self):
        p1 = Paper.objects.create(
            subject=self.subject,
            regulation=self.reg,
            year=2024,
            paper_type='regular',
            cloudinary_public_id='abhyas/papers/cn_2024',
            file_url='https://res.cloudinary.com/demo/raw/upload/cn_2024.pdf',
            uploaded_by=self.user,
        )
        p1.branches.add(self.branch_cse, self.branch_ece)
        self.assertEqual(p1.effective_uploader_name, 'Student One')

        # Null cloudinary_public_id allowed multiple times (pre-upload/draft compatibility)
        Paper.objects.create(
            subject=self.subject,
            regulation=self.reg,
            year=2023,
            paper_type='supply',
            cloudinary_public_id=None,
        )
        Paper.objects.create(
            subject=self.subject,
            regulation=self.reg,
            year=2022,
            paper_type='mid',
            cloudinary_public_id=None,
        )

        # Duplicate non-null cloudinary_public_id blocked
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Paper.objects.create(
                    subject=self.subject,
                    regulation=self.reg,
                    year=2025,
                    paper_type='regular',
                    cloudinary_public_id='abhyas/papers/cn_2024',
                )

        # Deleting referenced subject is protected
        with self.assertRaises(ProtectedError):
            self.subject.delete()

    def test_important_question_validation_and_uniqueness(self):
        empty_iq = ImportantQuestion(
            subject=self.subject,
            regulation=self.reg,
            unit=1,
            question_type='short',
            question_number=1,
            question_text='   ',
        )
        with self.assertRaises(ValidationError):
            empty_iq.full_clean()

        iq1 = ImportantQuestion.objects.create(
            subject=self.subject,
            regulation=self.reg,
            unit=1,
            question_type='short',
            question_number=1,
            question_text='Explain OSI model layers.',
            uploaded_by=self.user,
        )
        iq1.full_clean()

        with self.assertRaises(IntegrityError):
            ImportantQuestion.objects.create(
                subject=self.subject,
                regulation=self.reg,
                unit=1,
                question_type='short',
                question_number=1,
                question_text='Duplicate slot.',
            )

    def test_submissions_and_bookmarks_constraints(self):
        pyq_sub = PYQSubmission.objects.create(
            submitter=self.user,
            subject=self.subject,
            regulation=self.reg,
            year=2024,
            paper_type='regular',
            original_filename='cn_2024.pdf',
        )
        self.assertEqual(pyq_sub.subject_name, 'Computer Networks')
        self.assertEqual(pyq_sub.subject_code, 'CS501PC')

        iq_sub = IQSubmission.objects.create(
            submitter=self.user,
            subject=self.subject,
            regulation=self.reg,
            unit=2,
            question_type='long',
        )
        IQSubmissionQuestion.objects.create(
            submission=iq_sub,
            question_number=1,
            question_text='Explain TCP congestion control.',
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                IQSubmissionQuestion.objects.create(
                    submission=iq_sub,
                    question_number=1,
                    question_text='Duplicate Q1',
                )

        paper = Paper.objects.create(
            subject=self.subject,
            regulation=self.reg,
            year=2024,
            paper_type='regular',
        )
        Bookmark.objects.create(user=self.user, paper=paper)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Bookmark.objects.create(user=self.user, paper=paper)

        RecentPaperView.objects.create(user=self.user, paper=paper)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RecentPaperView.objects.create(user=self.user, paper=paper)
