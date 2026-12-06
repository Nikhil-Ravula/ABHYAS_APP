"""Merge PYQs and Important Questions from an older ABHYAS SQLite database."""
import os
import sqlite3
from pathlib import Path

import requests
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max, Q

from apps.academics.models import Branch, Regulation, Subject
from apps.papers.models import ImportantQuestion, Paper
from apps.uploads.services import (
    CloudinaryConfigError,
    is_cloudinary_configured,
    upload_iq_attachment,
    upload_pdf,
)

IMAGE_EXTS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}


def _merge_hashtags(existing: str, extra: str, max_len: int = 500) -> str:
    seen = []
    seen_lower = set()
    for chunk in f'{existing},{extra}'.split(','):
        token = chunk.strip()
        if token and token.lower() not in seen_lower:
            seen_lower.add(token.lower())
            seen.append(token)
    joined = ', '.join(seen)
    return joined[:max_len]


def _proxies_from_env():
    proxies = {}
    https_proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    http_proxy = os.environ.get('HTTP_PROXY') or os.environ.get('http_proxy')
    if https_proxy:
        proxies['https'] = https_proxy.strip()
    if http_proxy:
        proxies['http'] = http_proxy.strip()
    return proxies or None


def _resolve_cloudinary_asset(
    raw_file: str,
    cloud_name: str,
    check_http: bool = True,
    session: requests.Session | None = None,
) -> tuple[str, str, str, int]:
    """Return (public_id, resource_type, secure_url, file_size) for an old file path."""
    cleaned = (raw_file or '').strip().lstrip('/')
    if not cleaned:
        return '', '', '', 0

    ext = Path(cleaned).suffix.lstrip('.').lower() or 'pdf'
    # Keep full path with extension for raw PDFs, strip extension for image public_id
    image_public_id = cleaned[: -(len(ext) + 1)] if cleaned.lower().endswith(f'.{ext}') else cleaned

    if cleaned.startswith(('http://', 'https://')):
        resource_type = 'image' if ext in IMAGE_EXTS else 'raw'
        return cleaned[:191], resource_type, cleaned, 0

    candidates = (
        [('image', image_public_id), ('raw', cleaned)]
        if ext in IMAGE_EXTS
        else [('raw', cleaned), ('image', image_public_id)]
    )

    if cloud_name and check_http:
        http = session or requests
        proxies = _proxies_from_env()
        for rtype, pub_id in candidates:
            url = f'https://res.cloudinary.com/{cloud_name}/{rtype}/upload/{cleaned}'
            try:
                resp = http.head(url, allow_redirects=True, timeout=8, proxies=proxies)
                if resp.status_code == 200:
                    size = int(resp.headers.get('Content-Length') or 0)
                    return pub_id[:191], rtype, url, size
            except requests.RequestException:
                pass

    default_rtype, default_pub_id = candidates[0]
    default_url = (
        f'https://res.cloudinary.com/{cloud_name}/{default_rtype}/upload/{cleaned}'
        if cloud_name
        else ''
    )
    return default_pub_id[:191], default_rtype, default_url, 0


class Command(BaseCommand):
    help = 'Safely merge PYQs and Important Questions from an old ABHYAS SQLite database.'

    def add_arguments(self, parser):
        parser.add_argument('db_path', type=str, help='Path to the old ABHYAS SQLite database file.')
        parser.add_argument(
            '--cloud-name',
            type=str,
            default='',
            help='Cloudinary cloud name used by the old database (defaults to CLOUDINARY_CLOUD_NAME).',
        )
        parser.add_argument(
            '--local-media-dir',
            type=str,
            default='',
            help='Optional local folder containing old media files if they were not on Cloudinary.',
        )
        parser.add_argument(
            '--skip-url-check',
            action='store_true',
            help='Skip HTTP HEAD checks against Cloudinary while building asset URLs.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Simulate the merge and roll back all DB writes at the end.',
        )

    def handle(self, *args, **options):
        db_path = Path(options['db_path']).expanduser()
        if not db_path.is_file():
            raise CommandError(f'Old database file not found: {db_path}')

        cloud_name = (
            options['cloud_name'].strip()
            or (getattr(settings, 'CLOUDINARY_CLOUD_NAME', '') or '').strip()
        )
        local_media_dir = Path(options['local_media_dir']).expanduser() if options['local_media_dir'] else None
        check_http = not options['skip_url_check']
        dry_run = options['dry_run']

        if not cloud_name and not local_media_dir:
            raise CommandError(
                'Set CLOUDINARY_CLOUD_NAME in .env or pass --cloud-name / --local-media-dir so file URLs can be resolved.'
            )

        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.cursor()
            tables = {
                row[0]
                for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if 'pyqapp_paper' not in tables and 'pyqapp_importantquestionentry' not in tables:
                raise CommandError(
                    'Expected tables pyqapp_paper / pyqapp_importantquestionentry were not found in this SQLite file.'
                )

            paper_rows = (
                cur.execute('SELECT * FROM pyqapp_paper ORDER BY id').fetchall()
                if 'pyqapp_paper' in tables
                else []
            )
            iq_rows = (
                cur.execute('SELECT * FROM pyqapp_importantquestionentry ORDER BY id').fetchall()
                if 'pyqapp_importantquestionentry' in tables
                else []
            )
        finally:
            conn.close()

        stats = {
            'regulations_created': 0,
            'branches_created': 0,
            'subjects_created': 0,
            'papers_created': 0,
            'papers_skipped': 0,
            'iq_created': 0,
            'iq_skipped': 0,
            'iq_renumbered': 0,
        }

        reg_cache: dict[str, Regulation] = {r.code: r for r in Regulation.objects.all()}
        branch_cache: dict[str, Branch] = {b.code: b for b in Branch.objects.all()}

        def get_regulation(code_raw: str) -> Regulation:
            code = (code_raw or 'R22').strip().upper()
            if code in reg_cache:
                return reg_cache[code]
            reg, created = Regulation.objects.get_or_create(
                code=code,
                defaults={'name': f'{code} Regulation'},
            )
            reg_cache[code] = reg
            if created:
                stats['regulations_created'] += 1
            return reg

        def get_branches(branch_csv: str) -> list[Branch]:
            result = []
            for part in (branch_csv or '').split(','):
                code = part.strip().upper()
                if not code:
                    continue
                if code not in branch_cache:
                    br, created = Branch.objects.get_or_create(
                        code=code,
                        defaults={'name': code},
                    )
                    branch_cache[code] = br
                    if created:
                        stats['branches_created'] += 1
                result.append(branch_cache[code])
            return result

        def get_subject(name_raw: str, hashtags: str, reg: Regulation, branches: list[Branch]) -> Subject:
            clean_name = ' '.join((name_raw or '').split()) or 'General'
            subj = Subject.objects.filter(
                Q(name__iexact=clean_name) | Q(code__iexact=clean_name)
            ).first()
            if subj is None:
                subj = Subject.objects.create(
                    name=clean_name[:180],
                    hashtags=_merge_hashtags('', hashtags),
                )
                stats['subjects_created'] += 1
            else:
                merged = _merge_hashtags(subj.hashtags, hashtags)
                if merged != subj.hashtags:
                    subj.hashtags = merged
                    subj.save(update_fields=['hashtags', 'updated_at'])

            subj.regulations.add(reg)
            if branches:
                subj.branches.add(*branches)
            return subj

        def resolve_local_file(raw_file: str) -> Path | None:
            if not local_media_dir or not raw_file:
                return None
            rel = raw_file.strip().lstrip('/')
            candidates = [local_media_dir / rel]
            if rel.startswith('media/'):
                candidates.append(local_media_dir / rel[len('media/'):])
            for candidate in candidates:
                if candidate.is_file():
                    return candidate
            return None

        http_session = requests.Session()
        valid_paper_types = {choice[0] for choice in Paper.PAPER_TYPES}

        with transaction.atomic():
            # 1. Merge Papers (PYQs)
            for row in paper_rows:
                reg = get_regulation(row['regulation'])
                branches = get_branches(row['branch'])
                subject = get_subject(row['subject'], row['hashtags'] or '', reg, branches)

                year = int(row['year'] or 2024)
                paper_type = (row['paper_type'] or 'regular').strip().lower()
                if paper_type not in valid_paper_types:
                    paper_type = 'regular'
                orig_name = (row['original_filename'] or Path(row['file'] or '').name)[:255]
                raw_file = (row['file'] or '').strip()
                ext = Path(raw_file).suffix.lstrip('.').lower() or 'pdf'

                pub_id, rtype, file_url, file_size = _resolve_cloudinary_asset(
                    raw_file,
                    cloud_name=cloud_name,
                    check_http=check_http,
                    session=http_session,
                )

                local_path = resolve_local_file(raw_file)
                if local_path is not None and not dry_run and is_cloudinary_configured() and ext == 'pdf':
                    try:
                        uploaded = upload_pdf(
                            SimpleUploadedFile(
                                orig_name or local_path.name,
                                local_path.read_bytes(),
                                content_type='application/pdf',
                            ),
                            filename=orig_name or local_path.name,
                        )
                        pub_id = uploaded.public_id
                        rtype = uploaded.resource_type
                        file_url = uploaded.secure_url
                        file_size = uploaded.file_size
                    except CloudinaryConfigError:
                        pass

                duplicate = None
                if pub_id:
                    duplicate = Paper.objects.filter(cloudinary_public_id=pub_id).first()
                elif orig_name:
                    duplicate = Paper.objects.filter(
                        subject=subject,
                        regulation=reg,
                        year=year,
                        paper_type=paper_type,
                        original_filename=orig_name,
                    ).first()

                if duplicate is not None:
                    stats['papers_skipped'] += 1
                    continue

                paper = Paper.objects.create(
                    subject=subject,
                    regulation=reg,
                    year=year,
                    paper_type=paper_type,
                    hashtags=_merge_hashtags('', row['hashtags'] or ''),
                    cloudinary_public_id=pub_id or None,
                    cloudinary_resource_type=rtype or 'raw',
                    file_url=file_url,
                    original_filename=orig_name,
                    file_size=file_size,
                    file_format=ext[:20],
                    display_name='ABHYAS',
                    is_active=True,
                )
                if branches:
                    paper.branches.add(*branches)
                stats['papers_created'] += 1

            # 2. Merge Important Questions
            for row in iq_rows:
                reg = get_regulation(row['regulation'])
                branches = get_branches(row['branch'])
                subject = get_subject(row['subject'], row['hashtags'] or '', reg, branches)

                unit = max(1, min(5, int(row['unit'] or 1)))
                q_type = (row['question_type'] or 'long').strip().lower()
                if q_type not in {'short', 'long'}:
                    q_type = 'long'
                q_num = max(1, int(row['question_number'] or 1))
                q_text = (row['question_text'] or '').strip()
                raw_file = (row['file'] or '').strip()
                orig_name = (row['original_filename'] or Path(raw_file).name)[:255]
                ext = Path(raw_file).suffix.lstrip('.').lower() if raw_file else ''

                att_pub_id, att_rtype, att_url, att_size = ('', '', '', 0)
                if raw_file:
                    att_pub_id, att_rtype, att_url, att_size = _resolve_cloudinary_asset(
                        raw_file,
                        cloud_name=cloud_name,
                        check_http=check_http,
                        session=http_session,
                    )
                    local_path = resolve_local_file(raw_file)
                    if local_path is not None and not dry_run and is_cloudinary_configured():
                        uploaded = upload_iq_attachment(
                            SimpleUploadedFile(orig_name or local_path.name, local_path.read_bytes()),
                            filename=orig_name or local_path.name,
                        )
                        att_pub_id = uploaded.public_id
                        att_rtype = uploaded.resource_type
                        att_url = uploaded.secure_url
                        att_size = uploaded.file_size

                if not q_text and not att_url and not att_pub_id:
                    stats['iq_skipped'] += 1
                    continue

                # Check exact duplicate in current DB regardless of question_number
                already_exists = ImportantQuestion.objects.filter(
                    subject=subject,
                    regulation=reg,
                    unit=unit,
                    question_type=q_type,
                    question_text=q_text,
                    attachment_public_id=att_pub_id,
                ).exists()
                if already_exists:
                    stats['iq_skipped'] += 1
                    continue

                # Preserve unique (subject, regulation, unit, question_type, question_number)
                slot_taken = ImportantQuestion.objects.filter(
                    subject=subject,
                    regulation=reg,
                    unit=unit,
                    question_type=q_type,
                    question_number=q_num,
                ).exists()
                if slot_taken:
                    max_num = (
                        ImportantQuestion.objects.filter(
                            subject=subject,
                            regulation=reg,
                            unit=unit,
                            question_type=q_type,
                        ).aggregate(m=Max('question_number'))['m']
                        or 0
                    )
                    q_num = max_num + 1
                    stats['iq_renumbered'] += 1

                iq = ImportantQuestion.objects.create(
                    subject=subject,
                    regulation=reg,
                    unit=unit,
                    question_type=q_type,
                    question_number=q_num,
                    question_text=q_text,
                    hashtags=_merge_hashtags('', row['hashtags'] or ''),
                    attachment_public_id=att_pub_id,
                    attachment_resource_type=att_rtype,
                    attachment_url=att_url,
                    attachment_filename=orig_name,
                    attachment_size=att_size,
                    attachment_format=ext[:20],
                    is_active=True,
                )
                if branches:
                    iq.branches.add(*branches)
                stats['iq_created'] += 1

            if dry_run:
                transaction.set_rollback(True)

        prefix = '[DRY RUN] ' if dry_run else ''
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefix}Merge complete — "
                f"Subjects +{stats['subjects_created']}, "
                f"Papers +{stats['papers_created']} (skipped {stats['papers_skipped']}), "
                f"IQs +{stats['iq_created']} (skipped {stats['iq_skipped']}, renumbered {stats['iq_renumbered']})."
            )
        )
