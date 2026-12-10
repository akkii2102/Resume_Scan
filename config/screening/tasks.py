"""
ResumeScan AI — Asynchronous Screening Tasks
Enforces Zero-Retention:
- Never persists raw resume documents or extracted resume text in Celery task arguments or result backends.
- Transient buffers are immediately cleaned up.
"""
import logging
from celery import shared_task
from django.db.models import F

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=5)
def finalize_batch_screening(self, batch_id: str):
    """
    Asynchronous task to summarize batch statistics, update usage metering,
    and trigger any background webhooks or notifications.
    Takes only batch_id (UUID string) — zero resume text or file bytes in args.
    """
    from apps.screening.models import Batch, Candidate

    try:
        batch = Batch.objects.get(id=batch_id)
        candidates = Candidate.objects.filter(batch=batch)

        batch.selected_count = candidates.filter(status='Selected').count()
        batch.rejected_count = candidates.filter(status='Rejected').count()
        batch.needs_review_count = candidates.filter(status='Needs Review').count()
        batch.status = 'completed'
        batch.save()

        # Update client usage
        client = batch.client
        client.resumes_scanned_this_month = F('resumes_scanned_this_month') + batch.total_files
        client.save()
        client.refresh_from_db()

        logger.info(f"Batch {batch_id} finalized asynchronously: {batch.total_files} candidates processed.")
        return {"status": "completed", "batch_id": str(batch_id), "total": batch.total_files}

    except Exception as exc:
        logger.error(f"Error finalizing batch {batch_id}: {exc}")
        raise self.retry(exc=exc)
