"""Phase 6 comprehensive API integration tests."""
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.academics.models import Branch, Regulation, Subject
from apps.papers.models import ImportantQuestion, Paper
from tests.test_cloudinary_service import make_valid_pdf_bytes, make_valid_png_bytes

User = get_user_model()


class AbhyasAPITests(APITestCase):
    def setUp(self):
        self.reg_r22 = Regulation.objects.create(code='R22', name='R22 Regulation')
        self.reg_r18 = Regulation.objects.create(code='R18', name='R18 Regulation')
        self.branch_cse = Branch.objects.create(code='CSE', name='Computer Science')
        self.branch_ece = Branch.objects.create(code='ECE', name='Electronics')

        self.subject_cn = Subject.objects.create(
            name='Computer Networks',
            code='CS501PC',
            hashtags='cn,networking',
        )
        self.subject_cn.branches.add(self.branch_cse)
        self.subject_cn.regulations.add(self.reg_r22)

        self.subject_os = Subject.objects.create(
            name='Operating Systems',
            code='CS402PC',
            hashtags='os,kernel',
        )
        self.subject_os.branches.add(self.branch_cse, self.branch_ece)
        self.subject_os.regulations.add(self.reg_r22, self.reg_r18)

        self.student = User.objects.create_user(
            username='alice',
            email='alice@example.com',
            password='StrongPassword123!',
            full_name='Alice Student',
            preferred_branch=self.branch_cse,
            preferred_regulation=self.reg_r22,
        )
        self.other_student = User.objects.create_user(
            username='bob',
            email='bob@example.com',
            password='StrongPassword123!',
        )
        self.staff_user = User.objects.create_user(
            username='staff1',
            email='staff1@example.com',
            password='StrongPassword123!',
            is_staff=True,
        )
        self.admin_user = User.objects.create_superuser(
            username='admin1',
            email='admin1@example.com',
            password='StrongPassword123!',
        )

        self.paper_cn = Paper.objects.create(
            subject=self.subject_cn,
            regulation=self.reg_r22,
            year=2024,
            paper_type='regular',
            title='CN Regular 2024',
            hashtags='cn,tcp',
            cloudinary_public_id='abhyas/papers/cn_2024.pdf',
            file_url='https://res.cloudinary.com/demo/raw/upload/abhyas/papers/cn_2024.pdf',
            original_filename='cn_2024.pdf',
            file_size=12345,
            sha256_checksum='1' * 64,
            uploaded_by=self.admin_user,
        )
        self.paper_cn.branches.add(self.branch_cse)

        self.paper_os = Paper.objects.create(
            subject=self.subject_os,
            regulation=self.reg_r18,
            year=2023,
            paper_type='supply',
            title='OS Supply 2023',
            hashtags='os,scheduling',
            cloudinary_public_id='abhyas/papers/os_2023.pdf',
            file_url='https://res.cloudinary.com/demo/raw/upload/abhyas/papers/os_2023.pdf',
            original_filename='os_2023.pdf',
            file_size=54321,
            sha256_checksum='2' * 64,
            uploaded_by=self.staff_user,
        )
        self.paper_os.branches.add(self.branch_ece)

        self.iq_cn = ImportantQuestion.objects.create(
            subject=self.subject_cn,
            regulation=self.reg_r22,
            unit=1,
            question_type='short',
            question_number=1,
            question_text='Compare OSI and TCP/IP reference models.',
            uploaded_by=self.admin_user,
        )
        self.iq_cn.branches.add(self.branch_cse)

    def _authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_unauthenticated_access_blocked_on_protected_endpoints(self):
        for url in (
            '/api/v1/auth/profile/',
            '/api/v1/academics/subjects/',
            '/api/v1/papers/',
            '/api/v1/bookmarks/',
            '/api/v1/uploads/pyq-submissions/',
        ):
            res = self.client.get(url)
            self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_register_login_refresh_profile_password_change_and_logout(self):
        # Register
        reg_res = self.client.post(
            '/api/v1/auth/register/',
            {
                'username': 'charlie',
                'email': 'Charlie@Example.com',
                'password': 'VeryStrongPassword99!',
                'full_name': 'Charlie',
                'preferred_branch': self.branch_cse.id,
                'preferred_regulation': self.reg_r22.id,
            },
            format='json',
        )
        self.assertEqual(reg_res.status_code, status.HTTP_201_CREATED)
        self.assertIn('access', reg_res.data['tokens'])
        self.assertEqual(reg_res.data['user']['email'], 'charlie@example.com')

        # Login with email instead of username
        login_res = self.client.post(
            '/api/v1/auth/login/',
            {'identifier': 'charlie@example.com', 'password': 'VeryStrongPassword99!'},
            format='json',
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        access = login_res.data['tokens']['access']
        refresh = login_res.data['tokens']['refresh']

        # Access profile with Bearer JWT
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        prof_res = self.client.get('/api/v1/auth/profile/')
        self.assertEqual(prof_res.status_code, status.HTTP_200_OK)
        self.assertEqual(prof_res.data['user']['username'], 'charlie')

        # Update profile (and ensure privilege escalation fields are ignored)
        patch_res = self.client.patch(
            '/api/v1/auth/profile/',
            {'full_name': 'Charlie Updated', 'is_superuser': True},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['user']['full_name'], 'Charlie Updated')
        self.assertEqual(patch_res.data['user']['role'], 'student')

        # Change password
        pw_res = self.client.post(
            '/api/v1/auth/change-password/',
            {'current_password': 'VeryStrongPassword99!', 'new_password': 'AnotherStrongPassword88!'},
            format='json',
        )
        self.assertEqual(pw_res.status_code, status.HTTP_200_OK)

        # Refresh token rotation
        refresh_res = self.client.post('/api/v1/auth/token/refresh/', {'refresh': refresh}, format='json')
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        new_refresh = refresh_res.data['refresh']

        # Logout blacklists new refresh token
        logout_res = self.client.post('/api/v1/auth/logout/', {'refresh': new_refresh}, format='json')
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)
        reuse_res = self.client.post('/api/v1/auth/token/refresh/', {'refresh': new_refresh}, format='json')
        self.assertEqual(reuse_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_academics_catalog_and_subject_search(self):
        self._authenticate(self.student)

        regs = self.client.get('/api/v1/academics/regulations/')
        self.assertEqual(regs.status_code, status.HTTP_200_OK)
        self.assertEqual(len(regs.data['results']), 2)

        branches = self.client.get('/api/v1/academics/branches/')
        self.assertEqual(branches.status_code, status.HTTP_200_OK)
        self.assertEqual(len(branches.data['results']), 2)

        subjects = self.client.get('/api/v1/academics/subjects/?search=CS501PC')
        self.assertEqual(subjects.status_code, status.HTTP_200_OK)
        self.assertEqual(subjects.data['count'], 1)
        self.assertEqual(subjects.data['results'][0]['name'], 'Computer Networks')

        catalog = self.client.get('/api/v1/academics/catalog/')
        self.assertEqual(catalog.status_code, status.HTTP_200_OK)
        self.assertIn('server_time', catalog.data)
        self.assertEqual(len(catalog.data['subjects']), 2)

    def test_papers_filtering_detail_download_dashboard_sync_and_iq_pdf(self):
        self._authenticate(self.student)

        # Filter by branch + regulation + year + paper_type
        res = self.client.get('/api/v1/papers/?branch=CSE&regulation=R22&year=2024&paper_type=regular')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['id'], self.paper_cn.id)

        # Detail increments view_count & records RecentPaperView
        detail = self.client.get(f'/api/v1/papers/{self.paper_cn.id}/')
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data['paper']['view_count'], 1)

        # Track download
        dl = self.client.post(f'/api/v1/papers/{self.paper_cn.id}/track-download/')
        self.assertEqual(dl.status_code, status.HTTP_200_OK)
        self.assertEqual(dl.data['download_count'], 1)
        self.assertEqual(dl.data['sha256_checksum'], '1' * 64)

        # Dashboard
        dash = self.client.get('/api/v1/papers/dashboard/')
        self.assertEqual(dash.status_code, status.HTTP_200_OK)
        self.assertEqual(len(dash.data['recently_viewed']), 1)
        self.assertEqual(dash.data['counts']['papers'], 2)

        # Sync endpoint
        sync = self.client.get('/api/v1/papers/sync/')
        self.assertEqual(sync.status_code, status.HTTP_200_OK)
        self.assertEqual(len(sync.data['papers']), 2)
        self.assertEqual(len(sync.data['important_questions']), 1)

        # IQ list & PDF generation
        iq_list = self.client.get('/api/v1/papers/important-questions/?unit=1&question_type=short')
        self.assertEqual(iq_list.status_code, status.HTTP_200_OK)
        self.assertEqual(iq_list.data['count'], 1)

        iq_pdf = self.client.get(f'/api/v1/papers/important-questions/pdf/?subject={self.subject_cn.id}')
        self.assertEqual(iq_pdf.status_code, status.HTTP_200_OK)
        self.assertEqual(iq_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(iq_pdf.content.startswith(b'%PDF-'))

    def test_bookmarks_owner_isolation(self):
        self._authenticate(self.student)
        add_res = self.client.post('/api/v1/bookmarks/', {'paper_id': self.paper_cn.id}, format='json')
        self.assertEqual(add_res.status_code, status.HTTP_201_CREATED)

        # Idempotent second add returns 200
        add_again = self.client.post('/api/v1/bookmarks/', {'paper_id': self.paper_cn.id}, format='json')
        self.assertEqual(add_again.status_code, status.HTTP_200_OK)

        # Other user cannot delete student's bookmark
        self._authenticate(self.other_student)
        del_other = self.client.delete(f'/api/v1/bookmarks/{self.paper_cn.id}/')
        self.assertEqual(del_other.status_code, status.HTTP_404_NOT_FOUND)

        self._authenticate(self.student)
        del_own = self.client.delete(f'/api/v1/bookmarks/{self.paper_cn.id}/')
        self.assertEqual(del_own.status_code, status.HTTP_200_OK)

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.upload')
    def test_student_pyq_and_iq_submission_and_admin_review_workflow(self, mock_upload):
        pdf_bytes = make_valid_pdf_bytes(b'submission-pdf')
        png_bytes = make_valid_png_bytes()

        mock_upload.side_effect = [
            {
                'public_id': 'abhyas/pending_pyq/sub1.pdf',
                'resource_type': 'raw',
                'secure_url': 'https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/pending_pyq/sub1.pdf',
                'bytes': len(pdf_bytes),
                'format': 'pdf',
            },
            {
                'public_id': 'abhyas/pending_iq/q1_img',
                'resource_type': 'image',
                'secure_url': 'https://res.cloudinary.com/demo-cloud/image/upload/abhyas/pending_iq/q1_img.png',
                'bytes': len(png_bytes),
                'format': 'png',
            },
        ]

        self._authenticate(self.student)

        # Student submits PYQ
        pyq_file = SimpleUploadedFile('daa_2024.pdf', pdf_bytes, content_type='application/pdf')
        pyq_res = self.client.post(
            '/api/v1/uploads/pyq-submissions/',
            {
                'subject_name': 'Design and Analysis of Algorithms',
                'subject_code': 'CS502PC',
                'regulation': 'R22',
                'branches': ['CSE'],
                'year': 2024,
                'paper_type': 'regular',
                'show_name': 'true',
                'file': pyq_file,
            },
            format='multipart',
        )
        self.assertEqual(pyq_res.status_code, status.HTTP_201_CREATED)
        pyq_sub_id = pyq_res.data['submission']['id']
        self.assertEqual(pyq_res.data['submission']['display_name'], 'Alice Student')

        # Student submits IQ batch with an image attachment on Q1
        iq_img = SimpleUploadedFile('graph.png', png_bytes, content_type='image/png')
        iq_res = self.client.post(
            '/api/v1/uploads/iq-submissions/',
            {
                'subject_name': 'Design and Analysis of Algorithms',
                'subject_code': 'CS502PC',
                'regulation': 'R22',
                'branches': ['CSE'],
                'unit': 3,
                'question_type': 'long',
                'questions': json.dumps([
                    {'question_number': 1, 'question_text': 'Explain Dijkstra algorithm.'},
                    {'question_number': 2, 'question_text': 'Explain Kruskal MST.'},
                ]),
                'file_1': iq_img,
            },
            format='multipart',
        )
        self.assertEqual(iq_res.status_code, status.HTTP_201_CREATED)
        iq_sub_id = iq_res.data['submission']['id']

        # Student cannot access admin review endpoints
        forbidden = self.client.get('/api/v1/uploads/review/pending/')
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)

        # Superuser reviews pending queue and accepts both
        self._authenticate(self.admin_user)
        pending = self.client.get('/api/v1/uploads/review/pending/')
        self.assertEqual(pending.status_code, status.HTTP_200_OK)
        self.assertEqual(len(pending.data['pyq_submissions']), 1)
        self.assertEqual(len(pending.data['iq_submissions']), 1)

        acc_pyq = self.client.post(
            f'/api/v1/uploads/review/pyq/{pyq_sub_id}/',
            {'action': 'accept', 'review_note': 'Verified clean PDF'},
            format='json',
        )
        self.assertEqual(acc_pyq.status_code, status.HTTP_200_OK)
        self.assertEqual(acc_pyq.data['submission']['status'], 'accepted')
        self.assertIsNotNone(acc_pyq.data['submission']['published_paper'])

        acc_iq = self.client.post(
            f'/api/v1/uploads/review/iq/{iq_sub_id}/',
            {'action': 'accept'},
            format='json',
        )
        self.assertEqual(acc_iq.status_code, status.HTTP_200_OK)
        self.assertEqual(acc_iq.data['submission']['status'], 'accepted')

        # Re-reviewing already accepted submission is blocked
        re_review = self.client.post(
            f'/api/v1/uploads/review/pyq/{pyq_sub_id}/',
            {'action': 'reject'},
            format='json',
        )
        self.assertEqual(re_review.status_code, status.HTTP_400_BAD_REQUEST)

        # Published paper & IQs are now searchable by students
        self._authenticate(self.other_student)
        search_paper = self.client.get('/api/v1/papers/?search=CS502PC')
        self.assertEqual(search_paper.status_code, status.HTTP_200_OK)
        self.assertEqual(search_paper.data['count'], 1)

        search_iq = self.client.get('/api/v1/papers/important-questions/?search=Dijkstra')
        self.assertEqual(search_iq.status_code, status.HTTP_200_OK)
        self.assertEqual(search_iq.data['count'], 1)
        self.assertTrue(search_iq.data['results'][0]['is_image'])

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.upload')
    def test_staff_direct_paper_upload_permissions_and_publish(self, mock_upload):
        pdf_bytes = make_valid_pdf_bytes(b'staff-direct-pdf')
        mock_upload.return_value = {
            'public_id': 'abhyas/papers/staff1.pdf',
            'resource_type': 'raw',
            'secure_url': 'https://res.cloudinary.com/demo-cloud/raw/upload/abhyas/papers/staff1.pdf',
            'bytes': len(pdf_bytes),
            'format': 'pdf',
        }

        # Student denied
        self._authenticate(self.student)
        f1 = SimpleUploadedFile('staff.pdf', pdf_bytes, content_type='application/pdf')
        denied = self.client.post(
            '/api/v1/uploads/admin/papers/',
            {'subject': self.subject_cn.id, 'regulation': 'R22', 'year': 2025, 'paper_type': 'mid', 'file': f1},
            format='multipart',
        )
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        # Staff allowed
        self._authenticate(self.staff_user)
        f2 = SimpleUploadedFile('staff.pdf', pdf_bytes, content_type='application/pdf')
        allowed = self.client.post(
            '/api/v1/uploads/admin/papers/',
            {
                'subject': self.subject_cn.id,
                'regulation': 'R22',
                'branches': ['CSE'],
                'year': 2025,
                'paper_type': 'mid',
                'file': f2,
            },
            format='multipart',
        )
        self.assertEqual(allowed.status_code, status.HTTP_201_CREATED)
        self.assertEqual(allowed.data['paper']['year'], 2025)

    def test_admin_users_directory_and_activity_tracking(self):
        # Unauthenticated and student/staff accounts cannot access superuser user analytics
        self.assertEqual(
            self.client.get('/api/v1/auth/admin/users/').status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self._authenticate(self.student)
        self.assertEqual(
            self.client.get('/api/v1/auth/admin/users/').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self._authenticate(self.staff_user)
        self.assertEqual(
            self.client.get(f'/api/v1/auth/admin/users/{self.student.id}/').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Student performs a search, views a paper, downloads it twice, and bookmarks it
        self._authenticate(self.student)
        self.assertEqual(
            self.client.get('/api/v1/papers/?search=Computer+Networks&regulation=R22').status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.get('/api/v1/papers/important-questions/?search=OSI').status_code,
            status.HTTP_200_OK,
        )
        # Delta sync should NOT add search log entries
        self.assertEqual(
            self.client.get('/api/v1/papers/?updated_after=2025-01-01T00:00:00Z').status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.get(f'/api/v1/papers/{self.paper_cn.id}/').status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post(f'/api/v1/papers/{self.paper_cn.id}/track-download/').status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post(f'/api/v1/papers/{self.paper_cn.id}/track-download/').status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post('/api/v1/bookmarks/', {'paper_id': self.paper_cn.id}, format='json').status_code,
            status.HTTP_201_CREATED,
        )

        # Superuser lists users and inspects student's searches and downloads
        self._authenticate(self.admin_user)
        listing = self.client.get('/api/v1/auth/admin/users/?search=alice')
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(listing.data['total_users'], 4)
        self.assertEqual(len(listing.data['users']), 1)
        alice_summary = listing.data['users'][0]
        self.assertEqual(alice_summary['username'], 'alice')
        self.assertEqual(alice_summary['searches_count'], 2)
        self.assertEqual(alice_summary['downloads_count'], 1)
        self.assertEqual(alice_summary['bookmarks_count'], 1)

        detail = self.client.get(f'/api/v1/auth/admin/users/{self.student.id}/')
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(len(detail.data['recent_searches']), 2)
        self.assertEqual(detail.data['recent_searches'][0]['query'], 'OSI')
        self.assertEqual(detail.data['recent_searches'][1]['query'], 'Computer Networks')
        self.assertEqual(detail.data['recent_searches'][1]['regulation'], 'R22')
        self.assertEqual(len(detail.data['downloaded_papers']), 1)
        self.assertEqual(detail.data['downloaded_papers'][0]['paper_id'], self.paper_cn.id)
        self.assertEqual(detail.data['downloaded_papers'][0]['download_count'], 2)
        self.assertEqual(len(detail.data['recent_views']), 1)
        self.assertEqual(len(detail.data['bookmarks']), 1)

    @override_settings(
        CLOUDINARY_CLOUD_NAME='demo-cloud',
        CLOUDINARY_API_KEY='123456',
        CLOUDINARY_API_SECRET='secret-value',
    )
    @patch('apps.uploads.services.cloudinary_service.cloudinary.uploader.upload')
    def test_staff_direct_iq_upload_permissions_and_publish(self, mock_upload):
        png_bytes = make_valid_png_bytes()
        mock_upload.return_value = {
            'public_id': 'abhyas/important_questions/q1_img',
            'resource_type': 'image',
            'secure_url': 'https://res.cloudinary.com/demo-cloud/image/upload/abhyas/important_questions/q1_img.png',
            'bytes': len(png_bytes),
            'format': 'png',
        }

        # Student denied
        self._authenticate(self.student)
        denied = self.client.post(
            '/api/v1/uploads/admin/important-questions/',
            {
                'subject': self.subject_cn.id,
                'regulation': 'R22',
                'unit': 1,
                'question_type': 'long',
                'questions': json.dumps([{'question_number': 1, 'question_text': 'Explain OSI model.'}]),
            },
            format='multipart',
        )
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        # Admin publishes directly without approval queue
        self._authenticate(self.admin_user)
        img_file = SimpleUploadedFile('diagram.png', png_bytes, content_type='image/png')
        allowed = self.client.post(
            '/api/v1/uploads/admin/important-questions/',
            {
                'subject': self.subject_cn.id,
                'regulation': 'R22',
                'branches': ['CSE'],
                'unit': 1,
                'question_type': 'long',
                'questions': json.dumps([{'question_number': 1, 'question_text': 'Explain TCP/IP.'}]),
                'file_1': img_file,
            },
            format='multipart',
        )
        self.assertEqual(allowed.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(allowed.data['important_questions']), 1)
        self.assertEqual(allowed.data['important_questions'][0]['question_text'], 'Explain TCP/IP.')
        self.assertTrue(allowed.data['important_questions'][0]['is_image'])

    def test_app_info_read_and_superuser_update(self):
        # Public GET allows startup update check even before login
        anon_get = self.client.get('/api/v1/info/')
        self.assertEqual(anon_get.status_code, status.HTTP_200_OK)
        self.assertIn('latest_version', anon_get.data['info'])

        self._authenticate(self.student)
        get_res = self.client.get('/api/v1/info/')
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)
        self.assertIn('about_us', get_res.data['info'])
        self.assertIn('contact_us', get_res.data['info'])

        # Student & staff cannot edit AppInfo
        self.assertEqual(
            self.client.patch('/api/v1/info/', {'about_us': 'Hacked'}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self._authenticate(self.staff_user)
        self.assertEqual(
            self.client.patch('/api/v1/info/', {'about_us': 'Staff edit'}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Superuser cannot set non-HTTPS update URL
        self._authenticate(self.admin_user)
        bad_url = self.client.patch(
            '/api/v1/info/',
            {'update_url': 'http://insecure.example.com/app.apk'},
            format='json',
        )
        self.assertEqual(bad_url.status_code, status.HTTP_400_BAD_REQUEST)

        # Superuser updates About Us, Contact Us, and App Update fields
        upd = self.client.patch(
            '/api/v1/info/',
            {
                'about_us': 'ABHYAS JNTU Study Portal',
                'contact_us': 'Email: support@abhyas.in',
                'latest_version': '1.0.1',
                'update_url': 'https://example.com/abhyas-1.0.1.apk',
                'force_update': True,
            },
            format='json',
        )
        self.assertEqual(upd.status_code, status.HTTP_200_OK)
        self.assertEqual(upd.data['info']['about_us'], 'ABHYAS JNTU Study Portal')
        self.assertEqual(upd.data['info']['contact_us'], 'Email: support@abhyas.in')
        self.assertEqual(upd.data['info']['latest_version'], '1.0.1')
        self.assertEqual(upd.data['info']['update_url'], 'https://example.com/abhyas-1.0.1.apk')
        self.assertTrue(upd.data['info']['force_update'])

    def test_app_release_manifest_and_apk_download(self):
        import json
        import tempfile
        from pathlib import Path
        from django.test import override_settings

        with tempfile.TemporaryDirectory() as tmp_dir:
            releases_dir = Path(tmp_dir)
            with override_settings(APP_RELEASES_DIR=releases_dir):
                missing_resp = self.client.get('/api/v1/app/latest.apk')
                self.assertEqual(missing_resp.status_code, status.HTTP_404_NOT_FOUND)

                (releases_dir / 'version.json').write_text(
                    json.dumps({'version': '1.2.3', 'force_update': True}),
                    encoding='utf-8',
                )
                apk_bytes = b'PK\x03\x04fake-apk-binary'
                (releases_dir / 'abhyas-latest.apk').write_bytes(apk_bytes)

                info_resp = self.client.get('/api/v1/info/')
                self.assertEqual(info_resp.status_code, status.HTTP_200_OK)
                info_payload = info_resp.data['info']
                self.assertEqual(info_payload['latest_version'], '1.2.3')
                self.assertTrue(info_payload['force_update'])
                self.assertTrue(info_payload['update_url'].endswith('/api/v1/app/latest.apk'))

                apk_resp = self.client.get('/api/v1/app/latest.apk')
                self.assertEqual(apk_resp.status_code, status.HTTP_200_OK)
                self.assertEqual(apk_resp['Content-Type'], 'application/vnd.android.package-archive')
                self.assertIn('ABHYAS-v1.2.3.apk', apk_resp['Content-Disposition'])
                self.assertEqual(b''.join(apk_resp.streaming_content), apk_bytes)

    def test_admin_iq_group_delete_permissions_and_cleanup(self):
        iq1 = ImportantQuestion.objects.create(
            subject=self.subject_cn,
            regulation=self.reg_r22,
            unit=1,
            question_type='long',
            question_number=1,
            question_text='Explain OSI model.',
            attachment_public_id='iq/osi_diagram_1',
            attachment_resource_type='image',
            attachment_url='https://res.cloudinary.com/demo/image/upload/iq/osi_diagram_1.png',
        )
        iq1.branches.add(self.branch_cse)
        iq_other = ImportantQuestion.objects.create(
            subject=self.subject_cn,
            regulation=self.reg_r22,
            unit=2,
            question_type='short',
            question_number=1,
            question_text='Define ARP.',
        )

        url = (
            f'/api/v1/uploads/admin/important-questions/delete-group/'
            f'?subject_id={self.subject_cn.id}&regulation={self.reg_r22.code}&unit=1&question_type=long'
        )
        self.client.credentials()
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_401_UNAUTHORIZED)

        self._authenticate(self.student)
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_403_FORBIDDEN)

        self._authenticate(self.staff_user)
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_403_FORBIDDEN)

        self._authenticate(self.admin_user)
        with patch('apps.uploads.views.delete_asset') as mock_del:
            with self.captureOnCommitCallbacks(execute=True):
                res = self.client.delete(url)

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['deleted_count'], 1)
        self.assertFalse(ImportantQuestion.objects.filter(pk=iq1.id).exists())
        self.assertTrue(ImportantQuestion.objects.filter(pk=iq_other.id).exists())
        mock_del.assert_called_once_with('iq/osi_diagram_1', resource_type='image')



