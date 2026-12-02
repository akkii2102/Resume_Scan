"""
ResumeScan AI — Reporting Views
On-demand in-memory Excel and PDF report downloads.
Zero-Retention: Documents are generated on-the-fly and streamed directly to HTTP response.
"""
from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse, HttpResponseForbidden
from django.contrib.auth.decorators import login_required
from core.decorators import tenant_required
from screening.models import Batch, Candidate
from reporting.services.excel import generate_batch_excel
from reporting.services.pdf import generate_batch_pdf
from platform_admin.models import Setting


@login_required
@tenant_required
def reports_dashboard_view(request):
    """
    Renders reports overview and batch dossiers download interface.
    Scoped strictly to the authenticated tenant.
    """
    tenant = request.tenant
    batches = Batch.objects.for_tenant(tenant).order_by('-created_at')
    candidates = Candidate.objects.for_tenant(tenant)

    total_batches = batches.count()
    total_candidates = candidates.count()
    total_selected = candidates.filter(status='Selected').count()
    total_rejected = candidates.filter(status='Rejected').count()
    total_needs_review = candidates.filter(status='Needs Review').count()

    total_evaluated = total_selected + total_rejected + total_needs_review
    qualification_rate = round((total_selected / total_evaluated * 100), 1) if total_evaluated > 0 else 0

    enable_pdf_reports = Setting.get_val('enable_pdf_reports', True)

    context = {
        'tenant': tenant,
        'client': tenant,
        'batches': batches,
        'total_batches': total_batches,
        'total_candidates': total_candidates,
        'total_selected': total_selected,
        'total_rejected': total_rejected,
        'total_needs_review': total_needs_review,
        'qualification_rate': qualification_rate,
        'enable_pdf_reports': enable_pdf_reports,
    }
    return render(request, 'client/reports.html', context)


@login_required
@tenant_required
def download_excel_view(request, batch_id):
    """
    Generates and downloads styled .xlsx file in memory.
    """
    tenant = request.tenant
    batch = get_object_or_404(Batch.objects.for_tenant(tenant), id=batch_id)
    candidates = Candidate.objects.for_tenant(tenant).filter(batch=batch)

    buffer = generate_batch_excel(batch, candidates)

    safe_title = "".join(c for c in batch.batch_name if c.isalnum() or c in (' ', '_', '-')).strip()
    filename = f"ResumeScan_{safe_title}_{str(batch.id)[:8]}.xlsx"

    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
@tenant_required
def download_pdf_view(request, batch_id):
    """
    Generates and downloads formatted PDF dossier in memory.
    """
    if not Setting.get_val('enable_pdf_reports', True):
        return HttpResponseForbidden("PDF export functionality is currently disabled by administrator.")

    tenant = request.tenant
    batch = get_object_or_404(Batch.objects.for_tenant(tenant), id=batch_id)
    candidates = Candidate.objects.for_tenant(tenant).filter(batch=batch)

    buffer = generate_batch_pdf(batch, candidates)

    safe_title = "".join(c for c in batch.batch_name if c.isalnum() or c in (' ', '_', '-')).strip()
    filename = f"ResumeScan_{safe_title}_{str(batch.id)[:8]}.pdf"

    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response
