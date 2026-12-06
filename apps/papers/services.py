"""PDF generation service for Important Questions."""
import io
import logging
import os
import unicodedata
from xml.sax.saxutils import escape

import requests
from reportlab.lib.colors import grey
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.platypus import HRFlowable, Image, Paragraph, SimpleDocTemplate, Spacer

logger = logging.getLogger(__name__)


def _draw_page_border(canvas, doc):
    width, height = letter
    canvas.saveState()
    canvas.setFont('Helvetica-Bold', 90)
    canvas.setFillColorRGB(0.92, 0.92, 0.92)
    canvas.translate(width / 2.0, height / 2.0)
    canvas.rotate(45)
    canvas.drawCentredString(0, 0, 'ABHYAS')
    canvas.restoreState()

    canvas.saveState()
    canvas.setStrokeColorRGB(0.35, 0.35, 0.35)
    canvas.setLineWidth(1.2)
    margin = 20
    canvas.rect(margin, margin, width - 2 * margin, height - 2 * margin)
    canvas.restoreState()


def build_iq_pdf_bytes(
    subject_name: str,
    questions,
    regulation_label: str = 'All',
    unit_label: str = 'All',
    type_label: str = 'All',
) -> bytes:
    """Render a clean bordered & watermarked PDF for a queryset/list of ImportantQuestion items."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=50,
        rightMargin=50,
        topMargin=50,
        bottomMargin=50,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('IQTitle', parent=styles['Title'], fontName='Helvetica-Bold')
    normal_style = ParagraphStyle(
        'IQNormal',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=11,
        leading=16,
        spaceAfter=4,
    )
    note_style = ParagraphStyle(
        'IQNote',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12,
        textColor=grey,
        spaceAfter=6,
    )
    footer_style = ParagraphStyle(
        'IQFooter',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=13,
        alignment=TA_CENTER,
    )

    story = [
        Paragraph(f'Important Questions: {escape(subject_name)}', title_style),
        Paragraph(
            f'Regulation: {escape(regulation_label)} | Unit: {escape(unit_label)} | Type: {escape(type_label)}',
            normal_style,
        ),
        Spacer(1, 12),
    ]

    proxies = {}
    https_proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    if https_proxy:
        proxies['https'] = https_proxy

    for q in questions:
        raw_text = (q.question_text or '').strip()
        if not raw_text and q.attachment_url:
            raw_text = '(See attached diagram/file)'
        normalized = unicodedata.normalize('NFKC', raw_text)

        label = f'<b>Q{q.question_number}.</b>'
        if normalized:
            story.append(Paragraph(f'{label} {escape(normalized)}', normal_style))
        else:
            story.append(Paragraph(label, normal_style))

        is_image = (q.attachment_format or '').lower() in {'jpg', 'jpeg', 'png', 'webp', 'gif'}
        if q.attachment_url and is_image:
            try:
                resp = requests.get(q.attachment_url, timeout=10, proxies=proxies or None)
                if resp.status_code == 200:
                    img_buf = io.BytesIO(resp.content)
                    reader = ImageReader(img_buf)
                    iw, ih = reader.getSize()
                    max_w = 380
                    if iw > max_w:
                        img_obj = Image(io.BytesIO(resp.content), width=max_w, height=max_w * (ih / float(iw)))
                    else:
                        img_obj = Image(io.BytesIO(resp.content), width=iw, height=ih)
                    story.append(Spacer(1, 4))
                    story.append(img_obj)
            except Exception as exc:
                logger.warning('Could not embed IQ attachment %s: %s', q.pk, exc)

        story.append(Spacer(1, 6))

    story.extend([
        Spacer(1, 20),
        HRFlowable(width='100%', thickness=1, color=grey),
        Spacer(1, 8),
        Paragraph(
            '<b>Please Note:</b> Based on previous examination trends, the probability of these '
            'Important Questions appearing in the examination is approximately <b>50%</b>. '
            'Use these to focus your revision, and be sure to cover your complete official syllabus '
            'for the best results.',
            note_style,
        ),
        Spacer(1, 14),
        Paragraph('ALL THE BEST!', footer_style),
    ])

    doc.build(story, onFirstPage=_draw_page_border, onLaterPages=_draw_page_border)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes

