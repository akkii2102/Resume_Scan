"""
ResumeScan AI — Communication Views
Rejection email modal handler and preview generator.
"""
import json
from django.shortcuts import get_object_or_404, redirect
from django.http import JsonResponse, HttpResponseBadRequest
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from core.decorators import tenant_required
from screening.models import Batch
from communication.services.mailer import dispatch_batch_rejection_emails
from platform_admin.models import Setting


@login_required
@tenant_required
def send_rejections_view(request, batch_id):
    """
    Triggers batch rejection emails after explicit recruiter confirmation.
    Accepts JSON body or multipart POST with template text.
    """
    tenant = request.tenant
    batch = get_object_or_404(Batch.objects.for_tenant(tenant), id=batch_id)

    if request.method != 'POST':
        return HttpResponseBadRequest("POST request required.")

    # Retrieve template from JSON or form post
    template_text = ""
    if request.content_type == 'application/json':
        try:
            data = json.loads(request.body)
            template_text = data.get('template', '').strip()
        except Exception:
            pass
    else:
        template_text = request.POST.get('template', '').strip()

    if not template_text:
        template_text = Setting.get_val(
            'rejection_email_template',
            "Dear {{candidate_name}},\n\nThank you for applying to {{company_name}}. We have decided to move forward with other candidates.\n\nBest regards,\n{{company_name}}"
        )

    results = dispatch_batch_rejection_emails(batch, tenant, template_text)

    # Return JSON for AJAX requests, redirect for standard form submissions
    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json':
        return JsonResponse({
            'success': True,
            'sent_count': results['sent_count'],
            'total_rejected': results['total_rejected'],
            'failed_count': results['failed_count'],
            'pending_count': results.get('pending_count', 0),
            'message': f"Sent {results['sent_count']} rejection emails successfully."
        })

    messages.success(request, f"Dispatched rejection notices to {results['sent_count']} candidates.")
    return redirect('batch_results', batch_id=batch.id)
