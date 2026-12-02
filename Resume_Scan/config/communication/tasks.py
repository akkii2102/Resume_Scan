"""
ResumeScan AI — Asynchronous Communication Tasks
Enforces Zero-Retention:
- Passes only batch_id and client_id (UUIDs) — never raw resumes or candidate text.
- Selected Candidate Guardrail: Selected candidates are strictly excluded.
"""
import logging
from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=10)
def dispatch_rejection_emails_task(self, batch_id: str, client_id: str, custom_template: str = ""):
    """
    Celery worker task to dispatch rejection notices asynchronously.
    """
    from apps.core.models import Client
    from apps.screening.models import Batch
    from apps.communication.services.mailer import dispatch_batch_rejection_emails

    try:
        client = Client.objects.get(id=client_id)
        batch = Batch.objects.for_tenant(client).get(id=batch_id)
        results = dispatch_batch_rejection_emails(batch, client, custom_template=custom_template)
        logger.info(
            f"Asynchronous rejection dispatch completed for batch {batch_id}: "
            f"{results.get('sent_count', 0)} sent, {results.get('failed_count', 0)} failed."
        )
        return results
    except Exception as exc:
        logger.error(f"Error in dispatch_rejection_emails_task for batch {batch_id}: {exc}")
        raise self.retry(exc=exc)
