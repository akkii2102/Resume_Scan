"""
ResumeScan AI — Celery Configuration
Includes Celery Beat periodic task schedule for monthly billing renewals.
"""
import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('resumescan')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

# ---------------------------------------------------------------------------
# Celery Beat schedule
# ---------------------------------------------------------------------------
app.conf.beat_schedule = {
    # Run daily at midnight UTC.
    # Resets quota only for clients whose current_period_end has actually passed,
    # so running daily is safe — no double-resets can occur.
    'reset-monthly-quotas-daily': {
        'task': 'apps.billing.tasks.reset_monthly_quotas_task',
        'schedule': crontab(hour=0, minute=0),
    },
}
app.conf.timezone = 'UTC'


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
