"""
ResumeScan AI — Monthly Quota Reset & Billing Anniversary Renewal Command
Resets resumes_scanned_this_month to 0 when billing period renews.
Handles calendar month-end variations (e.g. Jan 31 -> Feb 28/29) without blindly adding 30 days.
Validates subscription status so suspended accounts are not renewed.
"""
import calendar
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.core.models import Client


def calculate_next_billing_anniversary(current_end):
    """
    Computes the next monthly billing date handling month-end boundaries
    (e.g., Jan 31 -> Feb 28, March 31 -> April 30) preserving timezone.
    """
    year = current_end.year + (current_end.month // 12)
    month = (current_end.month % 12) + 1
    max_days = calendar.monthrange(year, month)[1]
    day = min(current_end.day, max_days)
    return current_end.replace(year=year, month=month, day=day)


class Command(BaseCommand):
    help = 'Resets monthly resume scanning quotas for active clients whose billing period has renewed.'

    def handle(self, *args, **options):
        now = timezone.now()
        # Strictly target active or trial clients whose period end has passed
        expired_clients = Client.objects.filter(
            current_period_end__isnull=False,
            current_period_end__lte=now,
            status__in=['active', 'trial']
        )

        reset_count = 0
        for client in expired_clients:
            client.resumes_scanned_this_month = 0
            client.current_period_start = client.current_period_end
            client.current_period_end = calculate_next_billing_anniversary(client.current_period_end)
            client.save(update_fields=['resumes_scanned_this_month', 'current_period_start', 'current_period_end'])
            reset_count += 1

        self.stdout.write(
            self.style.SUCCESS(f"Successfully processed renewals and reset quotas for {reset_count} client(s).")
        )
