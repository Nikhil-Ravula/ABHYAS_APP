"""Phase 7 end-to-end tests: Django Admin -> Cloudinary -> REST API workflows."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.academics.models import Branch, Regulation, Subject
from apps.papers.models import ImportantQuestion, Paper
from apps.uploads.models import PYQSubmission, SubmissionStatus
from tests.test_cloudinary_service import make_valid_pdf_bytes, make_valid_png_bytes

User = get_user_model()


class AdminWorkflowTests(APITestCase):
    def setUp(self):
        self.reg = Regulation.objects.create(code='R22', name='R22 Regulation')
        self.branch = Branch.objects.create(code='CSE', name='Computer Science')
        self.subject = Subject.objects.create(name='Compiler Design', code='CS601PC')
        self.subject.branches.add(self.branch)
        self.subject.regulations.add(self.reg)

        self.admin = User.objects.create_superuser(
            username='superadmin',
            email='superadmin@example.com',
            password='AdminPassword123!',
        )
        self.student = User.objects.create_user(
            username='student_user',
            email='student_user@example.com',
            password='StudentPassword123!',
        )

    def test_ordinary_student_cannot_access_django_admin(self):
        self.client.force_login(self.student)
        res = self.client.get('/admin/papers/paper/')
        self.assertEqual(res.status_code, status.HTTP_302_FOUND)
        self.assertIn('/admin/login/', res['Location'])

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.destroy')
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.upload')
    def test_admin_paper_upload_replace_delete_to_api_workflow(self, mock_upload, mock_destroy):
        pdf_v1 = make_valid_pdf_bytes(b'admin-paper-v1')
        pdf_v2 = make_valid_pdf_bytes(b'admin-paper-v2')
        mock_upload.side_effect = [
            {
                'public_id': 'abhyas/papers/admin_v1.pdf',
                'resource_type': 'raw',
                'secure_url': 'https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/papers/admin_v1.pdf',
                'bytes': len(pdf_v1),
                'format': 'pdf',
            },
            {
                'public_id': 'abhyas/papers/admin_v2.pdf',
                'resource_type': 'raw',
                'secure_url': 'https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/papers/admin_v2.pdf',
                'bytes': len(pdf_v2),
                'format': 'pdf',
            },
        ]
        mock_destroy.return_value = {'result': 'ok'}

        # 1. Admin creates Paper via Django Admin form
        self.client.force_login(self.admin)
        add_res = self.client.post(
            '/admin/papers/paper/add/',
            {
                'subject': self.subject.id,
                'regulation': self.reg.id,
                'branches': [self.branch.id],
                'year': 2024,
                'paper_type': 'regular',
                'title': 'Compiler Design Regular 2024',
                'hashtags': 'cd,compiler',
                'is_active': 'on',
                'pdf_upload': SimpleUploadedFile('cd_2024.pdf', pdf_v1, content_type='application/pdf'),
            },
        )
        self.assertEqual(add_res.status_code, status.HTTP_302_FOUND)
        paper = Paper.objects.get(cloudinary_public_id='abhyas/papers/admin_v1.pdf')
        self.assertEqual(paper.uploaded_by, self.admin)

        # 2. Student fetches Paper via REST API
        self.client.logout()
        self.client.force_authenticate(user=self.student)
        api_res = self.client.get('/api/v1/papers/?search=CS601PC')
        self.assertEqual(api_res.status_code, status.HTTP_200_OK)
        self.assertEqual(api_res.data['count'], 1)
        self.assertEqual(
            api_res.data['results'][0]['file_url'],
            'https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/papers/admin_v1.pdf',
        )

        # 3. Admin replaces PDF via Django Admin edit form -> old Cloudinary asset deleted on commit
        self.client.force_authenticate(user=None)
        self.client.force_login(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            edit_res = self.client.post(
                f'/admin/papers/paper/{paper.id}/change/',
                {
                    'subject': self.subject.id,
                    'regulation': self.reg.id,
                    'branches': [self.branch.id],
                    'year': 2025,
                    'paper_type': 'regular',
                    'title': 'Compiler Design Regular 2025',
                    'hashtags': 'cd,compiler',
                    'is_active': 'on',
                    'pdf_upload': SimpleUploadedFile('cd_2025.pdf', pdf_v2, content_type='application/pdf'),
                },
            )
        self.assertEqual(edit_res.status_code, status.HTTP_302_FOUND)
        paper.refresh_from_db()
        self.assertEqual(paper.cloudinary_public_id, 'abhyas/papers/admin_v2.pdf')
        self.assertEqual(paper.year, 2025)
        mock_destroy.assert_called_once_with(
            'abhyas/papers/admin_v1.pdf',
            resource_type='raw',
            invalidate=True,
        )

        # 4. Admin deletes Paper via Django Admin -> new Cloudinary asset deleted & removed from API
        mock_destroy.reset_mock()
        with self.captureOnCommitCallbacks(execute=True):
            del_res = self.client.post(
                f'/admin/papers/paper/{paper.id}/delete/',
                {'post': 'yes'},
            )
        self.assertEqual(del_res.status_code, status.HTTP_302_FOUND)
        self.assertFalse(Paper.objects.filter(pk=paper.id).exists())
        mock_destroy.assert_called_once_with(
            'abhyas/papers/admin_v2.pdf',
            resource_type='raw',
            invalidate=True,
        )

        self.client.logout()
        self.client.force_authenticate(user=self.student)
        api_after_del = self.client.get('/api/v1/papers/?search=CS601PC')
        self.assertEqual(api_after_del.data['count'], 0)

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.upload')
    def test_admin_iq_upload_and_submission_accept_action(self, mock_upload):
        png_bytes = make_valid_png_bytes()
        mock_upload.return_value = {
            'public_id': 'abhyas/iq_attachments/parse_tree',
            'resource_type': 'image',
            'secure_url': 'https://res.cloudinary.com/demo-cloud/image/upload/abhyas/iq_attachments/parse_tree.png',
            'bytes': len(png_bytes),
            'format': 'png',
        }

        self.client.force_login(self.admin)
        iq_res = self.client.post(
            '/admin/papers/importantquestion/add/',
            {
                'subject': self.subject.id,
                'regulation': self.reg.id,
                'branches': [self.branch.id],
                'unit': 2,
                'question_type': 'long',
                'question_number': 1,
                'question_text': 'Construct LL(1) parsing table.',
                'is_active': 'on',
                'attachment_upload': SimpleUploadedFile('parse.png', png_bytes, content_type='image/png'),
            },
        )
        self.assertEqual(iq_res.status_code, status.HTTP_302_FOUND)
        self.assertTrue(ImportantQuestion.objects.filter(subject=self.subject, unit=2).exists())

        # Admin bulk-accepts a pending student PYQSubmission
        sub = PYQSubmission.objects.create(
            submitter=self.student,
            subject=self.subject,
            regulation=self.reg,
            year=2023,
            paper_type='supply',
            cloudinary_public_id='abhyas/pending_pyq/cd_sub.pdf',
            file_url='https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/pending_pyq/cd_sub.pdf',
            original_filename='cd_sub.pdf',
            file_size=5000,
            sha256_checksum='9' * 64,
            display_name='Student Contributor',
        )
        sub.branches.add(self.branch)

        action_res = self.client.post(
            '/admin/uploads/pyqsubmission/',
            {
                'action': 'accept_selected_submissions',
                '_selected_action': [str(sub.id)],
            },
        )
        self.assertEqual(action_res.status_code, status.HTTP_302_FOUND)
        sub.refresh_from_db()
        self.assertEqual(sub.status, SubmissionStatus.ACCEPTED)
        self.assertIsNotNone(sub.published_paper)

