"""
ResumeScan AI — In-Memory Excel Export Service
Generates professionally styled .xlsx workbooks in-memory using openpyxl.
Zero-Retention Invariant: Streamed directly via io.BytesIO() with zero disk writes.
"""
import io
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


def generate_batch_excel(batch, candidates) -> io.BytesIO:
    """
    Creates an Excel spreadsheet containing evaluated candidate records.
    Returns in-memory BytesIO buffer.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Screening Report"
    ws.views.sheetView[0].showGridLines = True

    # Styling definitions
    title_font = Font(name='Arial', size=16, bold=True, color='1E1B4B')
    subtitle_font = Font(name='Arial', size=10, italic=True, color='4B5563')
    header_font = Font(name='Arial', size=11, bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='4F46E5', end_color='4F46E5', fill_type='solid')

    selected_fill = PatternFill(start_color='D1FAE5', end_color='D1FAE5', fill_type='solid')
    rejected_fill = PatternFill(start_color='FEE2E2', end_color='FEE2E2', fill_type='solid')
    review_fill = PatternFill(start_color='FEF3C7', end_color='FEF3C7', fill_type='solid')

    thin_border = Border(
        left=Side(style='thin', color='E5E7EB'),
        right=Side(style='thin', color='E5E7EB'),
        top=Side(style='thin', color='E5E7EB'),
        bottom=Side(style='thin', color='E5E7EB')
    )

    # Title block
    ws['A1'] = f"ResumeScan AI — Candidate Evaluation Report"
    ws['A1'].font = title_font
    ws['A2'] = f"Batch: {batch.batch_name} | Company: {batch.client.company_name} | Scanned: {batch.created_at.strftime('%Y-%m-%d %H:%M UTC')}"
    ws['A2'].font = subtitle_font

    # Headers
    headers = [
        "Candidate Name",
        "Status",
        "Evaluation Rationale",
        "Email",
        "Phone",
        "ML Similarity",
        "Scanned At",
        "Document Fingerprint (SHA-256)"
    ]

    row_num = 4
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=row_num, column=col_num)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    # Data Rows
    for candidate in candidates:
        row_num += 1
        ws.cell(row=row_num, column=1, value=candidate.candidate_name)

        status_cell = ws.cell(row=row_num, column=2, value=candidate.status)
        status_cell.alignment = Alignment(horizontal='center')
        if candidate.status == 'Selected':
            status_cell.fill = selected_fill
        elif candidate.status == 'Rejected':
            status_cell.fill = rejected_fill
        else:
            status_cell.fill = review_fill

        ws.cell(row=row_num, column=3, value=candidate.reason)
        ws.cell(row=row_num, column=4, value=candidate.email or 'N/A')
        ws.cell(row=row_num, column=5, value=candidate.phone or 'N/A')
        ws.cell(row=row_num, column=6, value=f"{int((candidate.ml_similarity_score or 0) * 100)}%")
        ws.cell(row=row_num, column=7, value=candidate.scanned_at.strftime('%Y-%m-%d %H:%M'))
        ws.cell(row=row_num, column=8, value=candidate.resume_file_hash)

        # Apply borders and alignment
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=row_num, column=c)
            cell.border = thin_border
            if c != 2:
                cell.alignment = Alignment(vertical='center')

    # Auto-adjust column widths
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            if cell.row >= 4:
                val = str(cell.value or '')
                if len(val) > max_len:
                    max_len = len(val)
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 50)

    # Save to memory buffer
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
