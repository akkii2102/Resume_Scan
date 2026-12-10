"""
ResumeScan AI — Billing Celery Tasks
Periodic tasks for monthly quota renewal and subscription management.
"""
from celery import shared_task
from django.core.management import call_command


@shared_task(name='apps.billing.tasks.reset_monthly_quotas_task')
def reset_monthly_quotas_task():
    """
    Celery task wrapper for the reset_monthly_quotas management command.
    Triggered daily at midnight UTC by Celery Beat.
    Resets resumes_scanned_this_month for clients whose billing period has renewed.
    Suspended clients are excluded.
    """
    call_command('reset_monthly_quotas')
