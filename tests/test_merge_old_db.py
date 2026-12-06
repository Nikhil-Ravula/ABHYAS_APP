"""Tests for merging PYQs and Important Questions from an older ABHYAS SQLite DB."""
import sqlite3
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.test import TestCase

from apps.academics.models import Branch, Regulation, Subject
from apps.papers.models import ImportantQuestion, Paper


def _build_legacy_db(path: Path) -> None:
    conn = sqlite3.connect(str(path))
    cur = conn.cursor()
    cur.execute(
        '''
        CREATE TABLE pyqapp_paper (
            id integer PRIMARY KEY AUTOINCREMENT,
            subject varchar(200),
            year integer,
            paper_type varchar(10),
            branch varchar(100),
            hashtags varchar(255),
            file varchar(100),
            original_filename varchar(255),
            uploaded_at datetime,
            uploaded_by_id integer,
            regulation varchar(5)
        )
        '''
    )
    cur.execute(
        '''
        CREATE TABLE pyqapp_importantquestionentry (
            id integer PRIMARY KEY AUTOINCREMENT,
            subject varchar(200),
            hashtags varchar(255),
            branch varchar(100),
            regulation varchar(5),
            unit integer,
            question_type varchar(10),
            question_number integer,
            question_text text,
            file varchar(100),
            original_filename varchar(255),
            uploaded_at datetime,
            uploaded_by_id integer
        )
        '''
    )
    cur.execute(
        '''
        INSERT INTO pyqapp_paper
        (subject, year, paper_type, branch, hashtags, file, original_filename, uploaded_at, uploaded_by_id, regulation)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            'Operating Systems',
            2024,
            'regular',
            'CSE,CSM',
            'os,operating systems',
            'media/papers/OS_2024_abc123.pdf',
            'OS 2024.pdf',
            '2026-05-14 10:00:00',
            1,
            'R22',
        ),
    )
    cur.execute(
        '''
        INSERT INTO pyqapp_importantquestionentry
        (subject, hashtags, branch, regulation, unit, question_type, question_number, question_text, file, original_filename, uploaded_at, uploaded_by_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            'Operating Systems',
            'os',
            'CSE,CSM',
            'R22',
            1,
            'short',
            1,
            'Define deadlock.',
            '',
            '',
            '2026-05-14 10:00:00',
            1,
        ),
    )
    cur.execute(
        '''
        INSERT INTO pyqapp_importantquestionentry
        (subject, hashtags, branch, regulation, unit, question_type, question_number, question_text, file, original_filename, uploaded_at, uploaded_by_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            'Operating Systems',
            'os',
            'CSE',
            'R22',
            1,
            'long',
            1,
            'Explain process scheduling.',
            'media/iq/sched_img_xyz123.png',
            'sched.png',
            '2026-05-14 10:05:00',
            1,
        ),
    )
    conn.commit()
    conn.close()


class MergeOldDbTests(TestCase):
    def test_dry_run_and_idempotent_merge_with_renumbering(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            legacy_db = Path(tmp_dir) / 'old.sqlite3'
            _build_legacy_db(legacy_db)

            # Seed an existing colliding Q1 with different text to verify auto-renumbering
            reg = Regulation.objects.create(code='R22', name='R22 Regulation')
            cse = Branch.objects.create(code='CSE', name='CSE')
            os_subj = Subject.objects.create(name='Operating Systems')
            os_subj.regulations.add(reg)
            os_subj.branches.add(cse)
            ImportantQuestion.objects.create(
                subject=os_subj,
                regulation=reg,
                unit=1,
                question_type='short',
                question_number=1,
                question_text='Existing live question 1.',
            )

            dry_out = StringIO()
            call_command(
                'merge_old_db',
                str(legacy_db),
                cloud_name='demo_cloud',
                skip_url_check=True,
                dry_run=True,
                stdout=dry_out,
            )
            self.assertIn('[DRY RUN]', dry_out.getvalue())
            self.assertEqual(Paper.objects.count(), 0)
            self.assertEqual(ImportantQuestion.objects.count(), 1)

            def fake_head(url, **kwargs):
                resp = MagicMock()
                if '/raw/upload/' in url and url.endswith('.pdf'):
                    resp.status_code = 200
                    resp.headers = {'Content-Length': '54321'}
                elif '/image/upload/' in url and url.endswith('.png'):
                    resp.status_code = 200
                    resp.headers = {'Content-Length': '12345'}
                else:
                    resp.status_code = 404
                    resp.headers = {}
                return resp

            out = StringIO()
            with patch('apps.papers.management.commands.merge_old_db.requests.Session.head', side_effect=fake_head):
                call_command(
                    'merge_old_db',
                    str(legacy_db),
                    cloud_name='demo_cloud',
                    stdout=out,
                )

            self.assertEqual(Paper.objects.count(), 1)
            paper = Paper.objects.get()
            self.assertEqual(paper.file_url, 'https://res.cloudinary.com/demo_cloud/raw/upload/media/papers/OS_2024_abc123.pdf')
            self.assertEqual(paper.file_size, 54321)
            self.assertEqual(set(paper.branches.values_list('code', flat=True)), {'CSE', 'CSM'})

            self.assertEqual(ImportantQuestion.objects.count(), 3)
            deadlock = ImportantQuestion.objects.get(question_text='Define deadlock.')
            self.assertEqual(deadlock.question_number, 2)  # renumbered cleanly
            sched = ImportantQuestion.objects.get(question_text='Explain process scheduling.')
            self.assertEqual(sched.attachment_url, 'https://res.cloudinary.com/demo_cloud/image/upload/media/iq/sched_img_xyz123.png')
            self.assertEqual(sched.attachment_resource_type, 'image')

            # Second run should be completely idempotent
            out2 = StringIO()
            call_command(
                'merge_old_db',
                str(legacy_db),
                cloud_name='demo_cloud',
                skip_url_check=True,
                stdout=out2,
            )
            self.assertIn('Papers +0 (skipped 1)', out2.getvalue())
            self.assertIn('IQs +0 (skipped 2', out2.getvalue())
            self.assertEqual(Paper.objects.count(), 1)
            self.assertEqual(ImportantQuestion.objects.count(), 3)

