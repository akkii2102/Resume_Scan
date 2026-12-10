"""
ResumeScan AI — Rejection Email Service & Human-in-the-Loop Mailer
Fundamental Guardrail:
Selected candidates must NEVER be messaged automatically.
Rejection emails require recruiter confirmation and strictly target Rejected candidates.
"""
import logging
from django.core.mail import send_mail
from django.conf import settings
from screening.models import Candidate, Batch

logger = logging.getLogger(__name__)


def interpolate_template(template_str: str, candidate_name: str, company_name: str, job_title: str) -> str:
    """
    Interpolates dynamic placeholders in the email template.
    """
    body = template_str or ""
    body = body.replace('{{candidate_name}}', candidate_name or "Candidate")
    body = body.replace('{{company_name}}', company_name or "Our Company")
    body = body.replace('{{job_title}}', job_title or "the position")
    return body


def dispatch_batch_rejection_emails(batch: Batch, client, custom_template: str = "") -> dict:
    """
    Dispatches personalized rejection emails to candidates marked as 'Rejected'.
    Selected candidates are strictly excluded.
    """
    if not custom_template or not custom_template.strip():
        try:
            from platform_admin.models import Setting
            custom_template = Setting.get_val(
                'rejection_email_template',
                "Dear {{candidate_name}},\n\nThank you for applying to {{company_name}} for {{job_title}}. We have decided to move forward with other candidates.\n\nBest regards,\n{{company_name}}"
            )
        except Exception:
            custom_template = (
                "Dear {{candidate_name}},\n\nThank you for applying to {{company_name}}. "
                "We have decided to move forward with other candidates.\n\nBest regards,\n{{company_name}}"
            )

    # Count all rejected candidates in batch for accurate status telemetry
    all_rejected = Candidate.objects.for_tenant(client).filter(
        batch=batch,
        status='Rejected'
    )
    total_rejected = all_rejected.count()

    # Strictly query only Rejected candidates with email addresses
    rejected_candidates = all_rejected.filter(
        email__isnull=False
    ).exclude(email='')

    sent_count = 0
    failed_count = 0

    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'ResumeScan AI <notifications@resumescan.example.com>')
    subject = f"Update regarding your application for {batch.batch_name} at {client.company_name}"

    for candidate in rejected_candidates:
        personalized_body = interpolate_template(
            custom_template,
            candidate_name=candidate.candidate_name,
            company_name=client.company_name,
            job_title=batch.batch_name
        )

        try:
            send_mail(
                subject=subject,
                message=personalized_body,
                from_email=from_email,
                recipient_list=[candidate.email],
                fail_silently=False,
            )
            candidate.rejection_email_sent = True
            candidate.save(update_fields=['rejection_email_sent'])
            sent_count += 1
        except Exception as exc:
            logger.error(f"Failed to send rejection email to {candidate.email}: {exc}")
            failed_count += 1

    pending_count = max(0, total_rejected - (sent_count + failed_count))

    return {
        'total_rejected': total_rejected,
        'eligible_count': rejected_candidates.count(),
        'sent_count': sent_count,
        'failed_count': failed_count,
        'pending_count': pending_count,
    }
