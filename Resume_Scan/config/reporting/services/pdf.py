"""
ResumeScan AI — In-Memory PDF Export Service
Generates clean executive PDF reports in memory using ReportLab.
Zero-Retention Invariant: Streamed directly via io.BytesIO() with zero disk writes.
"""
import io
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle


def generate_batch_pdf(batch, candidates) -> io.BytesIO:
    """
    Renders formatted evaluation summary PDF into an in-memory BytesIO buffer.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        rightMargin=30,
        leftMargin=30,
        topMargin=30,
        bottomMargin=30
    )

    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#1E1B4B')
    )

    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#4B5563')
    )

    cell_style = ParagraphStyle(
        'CellText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=10,
        textColor=colors.HexColor('#1F2937')
    )

    status_selected = ParagraphStyle(
        'StatusSelected',
        parent=cell_style,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#059669')
    )

    status_rejected = ParagraphStyle(
        'StatusRejected',
        parent=cell_style,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#DC2626')
    )

    status_review = ParagraphStyle(
        'StatusReview',
        parent=cell_style,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#D97706')
    )

    story = []

    # Title & Metadata
    # Logo where configured
    import os
    from django.conf import settings
    from reportlab.platypus import Image as ReportLabImage

    logo_path = getattr(batch.client, 'logo_path', None)
    if not logo_path and hasattr(settings, 'STATICFILES_DIRS') and settings.STATICFILES_DIRS:
        potential_logo = os.path.join(settings.STATICFILES_DIRS[0], 'images', 'logo.png')
        if os.path.exists(potential_logo):
            logo_path = potential_logo

    if logo_path and os.path.exists(logo_path):
        try:
            story.append(ReportLabImage(logo_path, width=120, height=36))
            story.append(Spacer(1, 8))
        except Exception:
            pass

    story.append(Paragraph("ResumeScan AI — Candidate Evaluation Dossier", title_style))
    story.append(Spacer(1, 6))

    meta_text = (
        f"<b>Batch ID:</b> {str(batch.id)} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Role / Batch:</b> {batch.batch_name} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Company:</b> {batch.client.company_name} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Scan Date:</b> {batch.created_at.strftime('%Y-%m-%d %H:%M UTC')} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Total Candidates:</b> {batch.total_files} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Selected:</b> {batch.selected_count} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Rejected:</b> {batch.rejected_count} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Needs Review:</b> {batch.needs_review_count}"
    )
    story.append(Paragraph(meta_text, meta_style))
    story.append(Spacer(1, 14))

    # Table Data Construction
    table_data = [[
        Paragraph("<b>Candidate Name</b>", cell_style),
        Paragraph("<b>Status</b>", cell_style),
        Paragraph("<b>Evaluation Rationale</b>", cell_style),
        Paragraph("<b>Contact</b>", cell_style),
        Paragraph("<b>Match</b>", cell_style),
        Paragraph("<b>SHA-256 Fingerprint</b>", cell_style)
    ]]

    for c in candidates:
        if c.status == 'Selected':
            s_par = Paragraph(c.status, status_selected)
        elif c.status == 'Rejected':
            s_par = Paragraph(c.status, status_rejected)
        else:
            s_par = Paragraph(c.status, status_review)

        contact_text = f"{c.email or 'N/A'}<br/>{c.phone or ''}"
        match_pct = f"{int((c.ml_similarity_score or 0) * 100)}%"
        hash_short = f"{c.resume_file_hash[:16]}..." if c.resume_file_hash else "N/A"

        table_data.append([
            Paragraph(c.candidate_name, cell_style),
            s_par,
            Paragraph(c.reason or "No details provided.", cell_style),
            Paragraph(contact_text, cell_style),
            Paragraph(match_pct, cell_style),
            Paragraph(hash_short, cell_style),
        ])

    col_widths = [120, 75, 290, 120, 45, 80]
    t = Table(table_data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#EEF2FF')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#312E81')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E5E7EB')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F9FAFB')]),
    ]))

    story.append(t)
    doc.build(story)
    buffer.seek(0)
    return buffer
