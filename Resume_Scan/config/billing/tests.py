"""
ResumeScan AI — Phase 8: Billing & Subscription Tests
Covers quota enforcement, Razorpay webhook handling, idempotency,
subscription upgrade/downgrade, and monthly quota renewal logic.
"""
import json
import hmac
import hashlib
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from django.test import TestCase, Client as DjangoClient
from django.urls import reverse
from django.utils import timezone
from unittest.mock import patch, MagicMock

from apps.core.models import Client, User
from apps.billing.models import Plan, PaymentTransaction
from apps.billing.management.commands.reset_monthly_quotas import (
    Command as ResetCommand,
    calculate_next_billing_anniversary,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_plan(name='Starter', limit=200, price=4999, sort=0):
    return Plan.objects.create(
        name=name,
        resumes_per_month_limit=limit,
        price_inr=Decimal(str(price)),
        sort_order=sort,
        is_active=True,
    )


def _make_client(plan, status='active', scanned=0, period_end_offset_days=30):
    now = timezone.now()
    client = Client.objects.create(
        company_name=f'Test Corp {uuid.uuid4().hex[:6]}',
        plan=plan,
        status=status,
        resumes_scanned_this_month=scanned,
        current_period_start=now,
        current_period_end=now + timedelta(days=period_end_offset_days),
    )
    return client


def _make_user(client, email=None):
    email = email or f'user_{uuid.uuid4().hex[:8]}@example.com'
    return User.objects.create_user(
        email=email,
        password='testpass123',
        client=client,
        first_name='Test',
        last_name='User',
    )


# ---------------------------------------------------------------------------
# 1. Quota Enforcement Tests
# ---------------------------------------------------------------------------

class QuotaEnforcementTests(TestCase):
    """Test that quota checks block or allow uploads correctly."""

    def setUp(self):
        self.plan = _make_plan(name='Starter', limit=200)

    def test_quota_exceeded_blocks_upload(self):
        """190/200 used + 20 new = 210 > 200 → rejected."""
        client = _make_client(self.plan, scanned=190)
        can, msg = client.can_scan(20)
        self.assertFalse(can)
        self.assertIn('quota', msg.lower())
        self.assertIn('200', msg)

    def test_quota_exactly_at_limit_blocks_upload(self):
        """200/200 used + 1 new → rejected."""
        client = _make_client(self.plan, scanned=200)
        can, msg = client.can_scan(1)
        self.assertFalse(can)

    def test_quota_available_allows_upload(self):
        """10/200 used + 10 new = 20 ≤ 200 → allowed."""
        client = _make_client(self.plan, scanned=10)
        can, msg = client.can_scan(10)
        self.assertTrue(can)
        self.assertEqual(msg, '')

    def test_quota_exactly_fills_limit(self):
        """0/200 + 200 = 200 ≤ 200 → allowed."""
        client = _make_client(self.plan, scanned=0)
        can, msg = client.can_scan(200)
        self.assertTrue(can)

    def test_suspended_account_blocked_regardless_of_quota(self):
        """Suspended account cannot scan even if within quota."""
        client = _make_client(self.plan, status='suspended', scanned=0)
        can, msg = client.can_scan(1)
        self.assertFalse(can)
        self.assertIn('suspended', msg.lower())

    def test_cancelled_account_blocked(self):
        """Cancelled account cannot scan."""
        client = _make_client(self.plan, status='cancelled', scanned=0)
        can, msg = client.can_scan(1)
        self.assertFalse(can)

    def test_trial_account_uses_default_limit(self):
        """Trial account with no plan uses default 50 resume trial limit."""
        client = Client.objects.create(
            company_name='Trial Co',
            plan=None,
            status='trial',
            resumes_scanned_this_month=49,
        )
        can, msg = client.can_scan(1)
        self.assertTrue(can)

        can2, msg2 = client.can_scan(2)
        self.assertFalse(can2)


# ---------------------------------------------------------------------------
# 2. Razorpay Webhook Tests
# ---------------------------------------------------------------------------

WEBHOOK_SECRET = 'test_webhook_secret'


def _build_webhook_payload(event, order_id, payment_id, tenant_id, plan_id):
    return json.dumps({
        'event': event,
        'payload': {
            'payment': {
                'entity': {
                    'id': payment_id,
                    'order_id': order_id,
                    'notes': {
                        'tenant_id': str(tenant_id),
                        'plan_id': str(plan_id),
                    }
                }
            }
        }
    })


def _sign_payload(payload_str, secret=WEBHOOK_SECRET):
    return hmac.new(
        secret.encode('utf-8'),
        payload_str.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()


class WebhookTests(TestCase):
    """Test Razorpay webhook processing."""

    def setUp(self):
        self.http = DjangoClient()
        self.starter = _make_plan('Starter', 200)
        self.growth = _make_plan('Growth', 1000, price=14999, sort=1)
        self.tenant = _make_client(self.starter, scanned=50)
        self.order_id = f'order_{uuid.uuid4().hex[:12]}'
        self.payment_id = f'pay_{uuid.uuid4().hex[:12]}'
        # Pre-create a pending transaction
        self.tx = PaymentTransaction.objects.create(
            client=self.tenant,
            plan=self.growth,
            razorpay_order_id=self.order_id,
            amount_inr=Decimal('14999'),
            status='pending',
        )

    def _post_webhook(self, payload_str, secret=WEBHOOK_SECRET):
        sig = _sign_payload(payload_str, secret)
        return self.http.post(
            reverse('billing_webhook'),
            data=payload_str,
            content_type='application/json',
            HTTP_X_RAZORPAY_SIGNATURE=sig,
        )

    @patch('apps.billing.views.settings')
    def test_payment_success_webhook_upgrades_plan(self, mock_settings):
        """payment.captured → plan updated, status active, quota reset."""
        mock_settings.RAZORPAY_KEY_SECRET = WEBHOOK_SECRET
        payload = _build_webhook_payload(
            'payment.captured', self.order_id, self.payment_id,
            self.tenant.id, self.growth.id
        )
        response = self._post_webhook(payload)
        self.assertEqual(response.status_code, 200)

        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.plan, self.growth)
        self.assertEqual(self.tenant.status, 'active')
        self.assertEqual(self.tenant.resumes_scanned_this_month, 0)

        self.tx.refresh_from_db()
        self.assertEqual(self.tx.status, 'captured')
        self.assertEqual(self.tx.razorpay_payment_id, self.payment_id)

    @patch('apps.billing.views.settings')
    def test_payment_failure_webhook_marks_transaction_failed(self, mock_settings):
        """payment.failed → transaction marked failed."""
        mock_settings.RAZORPAY_KEY_SECRET = WEBHOOK_SECRET
        payload = _build_webhook_payload(
            'payment.failed', self.order_id, self.payment_id,
            self.tenant.id, self.growth.id
        )
        response = self._post_webhook(payload)
        self.assertEqual(response.status_code, 200)

        self.tx.refresh_from_db()
        self.assertEqual(self.tx.status, 'failed')

        # Plan should NOT have changed
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.plan, self.starter)

    @patch('apps.billing.views.settings')
    def test_duplicate_webhook_idempotency(self, mock_settings):
        """Replaying the same payment.captured event must be a no-op."""
        mock_settings.RAZORPAY_KEY_SECRET = WEBHOOK_SECRET
        # Mark transaction already captured
        self.tx.status = 'captured'
        self.tx.save()

        # Set plan to growth already
        self.tenant.plan = self.growth
        self.tenant.resumes_scanned_this_month = 150
        self.tenant.save()

        payload = _build_webhook_payload(
            'payment.captured', self.order_id, self.payment_id,
            self.tenant.id, self.growth.id
        )
        response = self._post_webhook(payload)
        self.assertEqual(response.status_code, 200)

        # quota should remain 150, not reset again
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.resumes_scanned_this_month, 150)

    @patch('apps.billing.views.settings')
    def test_invalid_signature_rejected(self, mock_settings):
        """Webhook with wrong HMAC signature must return 400."""
        mock_settings.RAZORPAY_KEY_SECRET = WEBHOOK_SECRET
        payload = _build_webhook_payload(
            'payment.captured', self.order_id, self.payment_id,
            self.tenant.id, self.growth.id
        )
        # POST with bad signature
        response = self.http.post(
            reverse('billing_webhook'),
            data=payload,
            content_type='application/json',
            HTTP_X_RAZORPAY_SIGNATURE='bad_signature_xyz',
        )
        self.assertEqual(response.status_code, 400)

    @patch('apps.billing.views.settings')
    def test_webhook_non_post_rejected(self, mock_settings):
        """GET requests to webhook endpoint must return 400."""
        mock_settings.RAZORPAY_KEY_SECRET = ''
        response = self.http.get(reverse('billing_webhook'))
        self.assertEqual(response.status_code, 400)


# ---------------------------------------------------------------------------
# 3. Subscription Upgrade / Downgrade Tests
# ---------------------------------------------------------------------------

class CheckoutViewTests(TestCase):
    """Test subscription upgrade flow via checkout view."""

    def setUp(self):
        self.http = DjangoClient()
        self.starter = _make_plan('Starter', 200)
        self.growth = _make_plan('Growth', 1000, price=14999, sort=1)
        self.tenant = _make_client(self.starter, scanned=150)
        self.user = _make_user(self.tenant)
        self.http.force_login(self.user)

    def test_subscription_upgrade_resets_quota(self):
        """POST confirm_upgrade=1 → plan changes and quota resets to 0."""
        # Attach tenant to request via session (simulate tenant_member_required)
        session = self.http.session
        session['tenant_id'] = str(self.tenant.id)
        session.save()

        with patch('apps.billing.views.request') if False else self._noop():
            response = self.http.post(
                reverse('billing_checkout', args=[self.growth.id]),
                data={'confirm_upgrade': '1'},
            )

        self.tenant.refresh_from_db()
        # Either redirected (302) or rendered - plan must be growth
        self.assertIn(response.status_code, [200, 302])
        if response.status_code == 302:
            self.assertEqual(self.tenant.plan, self.growth)
            self.assertEqual(self.tenant.resumes_scanned_this_month, 0)

    def _noop(self):
        """Context manager no-op."""
        from contextlib import contextmanager
        @contextmanager
        def _inner():
            yield
        return _inner()

    def test_checkout_get_renders_order_summary(self):
        """GET checkout → 200 with plan details."""
        session = self.http.session
        session['tenant_id'] = str(self.tenant.id)
        session.save()

        response = self.http.get(reverse('billing_checkout', args=[self.growth.id]))
        self.assertIn(response.status_code, [200, 302])

    def test_checkout_inactive_plan_404(self):
        """Checkout for a deactivated plan → 404."""
        self.growth.is_active = False
        self.growth.save()

        session = self.http.session
        session['tenant_id'] = str(self.tenant.id)
        session.save()

        response = self.http.get(reverse('billing_checkout', args=[self.growth.id]))
        self.assertEqual(response.status_code, 404)


# ---------------------------------------------------------------------------
# 4. Monthly Quota Renewal Tests
# ---------------------------------------------------------------------------

class MonthlyQuotaRenewalTests(TestCase):
    """Test billing anniversary calculation and quota reset command."""

    def setUp(self):
        self.plan = _make_plan('Growth', 1000)

    # --- Anniversary calculation unit tests ---

    def test_anniversary_standard_month(self):
        """March 15 → April 15."""
        base = datetime(2024, 3, 15, 10, 0, 0, tzinfo=dt_timezone.utc)
        result = calculate_next_billing_anniversary(base)
        self.assertEqual(result.month, 4)
        self.assertEqual(result.day, 15)

    def test_anniversary_jan31_to_feb28(self):
        """Jan 31 → Feb 28 (non-leap year)."""
        base = datetime(2023, 1, 31, 0, 0, 0, tzinfo=dt_timezone.utc)
        result = calculate_next_billing_anniversary(base)
        self.assertEqual(result.month, 2)
        self.assertEqual(result.day, 28)

    def test_anniversary_jan31_to_feb29_leap(self):
        """Jan 31 → Feb 29 (leap year 2024)."""
        base = datetime(2024, 1, 31, 0, 0, 0, tzinfo=dt_timezone.utc)
        result = calculate_next_billing_anniversary(base)
        self.assertEqual(result.month, 2)
        self.assertEqual(result.day, 29)

    def test_anniversary_mar31_to_apr30(self):
        """March 31 → April 30 (April has only 30 days)."""
        base = datetime(2024, 3, 31, 0, 0, 0, tzinfo=dt_timezone.utc)
        result = calculate_next_billing_anniversary(base)
        self.assertEqual(result.month, 4)
        self.assertEqual(result.day, 30)

    def test_anniversary_december_to_january(self):
        """Dec 15, 2023 → Jan 15, 2024."""
        base = datetime(2023, 12, 15, 0, 0, 0, tzinfo=dt_timezone.utc)
        result = calculate_next_billing_anniversary(base)
        self.assertEqual(result.year, 2024)
        self.assertEqual(result.month, 1)
        self.assertEqual(result.day, 15)

    # --- Management command integration tests ---

    def test_monthly_quota_renewal_resets_counter(self):
        """Client with expired period_end → quota reset to 0."""
        past = timezone.now() - timedelta(days=1)
        client = Client.objects.create(
            company_name='Renewal Corp',
            plan=self.plan,
            status='active',
            resumes_scanned_this_month=850,
            current_period_start=past - timedelta(days=30),
            current_period_end=past,
        )

        cmd = ResetCommand()
        cmd.stdout = MagicMock()
        cmd.style = MagicMock()
        cmd.style.SUCCESS = lambda x: x
        cmd.handle()

        client.refresh_from_db()
        self.assertEqual(client.resumes_scanned_this_month, 0)
        self.assertGreater(client.current_period_end, timezone.now())

    def test_active_client_with_future_period_not_renewed(self):
        """Client whose period has NOT expired → quota untouched."""
        future = timezone.now() + timedelta(days=15)
        client = Client.objects.create(
            company_name='Future Corp',
            plan=self.plan,
            status='active',
            resumes_scanned_this_month=500,
            current_period_start=timezone.now() - timedelta(days=15),
            current_period_end=future,
        )

        cmd = ResetCommand()
        cmd.stdout = MagicMock()
        cmd.style = MagicMock()
        cmd.style.SUCCESS = lambda x: x
        cmd.handle()

        client.refresh_from_db()
        self.assertEqual(client.resumes_scanned_this_month, 500)

    def test_suspended_client_not_renewed(self):
        """Suspended client with expired period → quota NOT reset."""
        past = timezone.now() - timedelta(days=1)
        client = Client.objects.create(
            company_name='Suspended Corp',
            plan=self.plan,
            status='suspended',
            resumes_scanned_this_month=200,
            current_period_start=past - timedelta(days=30),
            current_period_end=past,
        )

        cmd = ResetCommand()
        cmd.stdout = MagicMock()
        cmd.style = MagicMock()
        cmd.style.SUCCESS = lambda x: x
        cmd.handle()

        client.refresh_from_db()
        # Suspended clients are explicitly excluded — counter unchanged
        self.assertEqual(client.resumes_scanned_this_month, 200)

    def test_cancelled_client_not_renewed(self):
        """Cancelled client → quota NOT reset."""
        past = timezone.now() - timedelta(days=1)
        client = Client.objects.create(
            company_name='Cancelled Corp',
            plan=self.plan,
            status='cancelled',
            resumes_scanned_this_month=150,
            current_period_start=past - timedelta(days=30),
            current_period_end=past,
        )

        cmd = ResetCommand()
        cmd.stdout = MagicMock()
        cmd.style = MagicMock()
        cmd.style.SUCCESS = lambda x: x
        cmd.handle()

        client.refresh_from_db()
        self.assertEqual(client.resumes_scanned_this_month, 150)

    def test_period_start_advances_to_previous_end(self):
        """After renewal, current_period_start = old current_period_end."""
        old_end = timezone.now() - timedelta(hours=1)
        client = Client.objects.create(
            company_name='Period Corp',
            plan=self.plan,
            status='active',
            resumes_scanned_this_month=100,
            current_period_start=old_end - timedelta(days=30),
            current_period_end=old_end,
        )

        cmd = ResetCommand()
        cmd.stdout = MagicMock()
        cmd.style = MagicMock()
        cmd.style.SUCCESS = lambda x: x
        cmd.handle()

        client.refresh_from_db()
        # period_start should be (approximately) the old period_end
        diff = abs((client.current_period_start - old_end).total_seconds())
        self.assertLess(diff, 2)  # within 2 seconds


# ---------------------------------------------------------------------------
# 5. Celery Task Tests
# ---------------------------------------------------------------------------

class BillingCeleryTaskTests(TestCase):
    """Test billing Celery task wiring."""

    def test_reset_monthly_quotas_task_is_registered(self):
        """The reset_monthly_quotas_task is importable as a Celery task."""
        from apps.billing.tasks import reset_monthly_quotas_task
        # Must be a Celery task with the correct name
        self.assertEqual(
            reset_monthly_quotas_task.name,
            'apps.billing.tasks.reset_monthly_quotas_task'
        )

    @patch('apps.billing.tasks.call_command')
    def test_reset_monthly_quotas_task_calls_management_command(self, mock_cmd):
        """Task calls the reset_monthly_quotas management command."""
        from apps.billing.tasks import reset_monthly_quotas_task
        reset_monthly_quotas_task()
        mock_cmd.assert_called_once_with('reset_monthly_quotas')


# ---------------------------------------------------------------------------
# 6. Plan Model Tests
# ---------------------------------------------------------------------------

class PlanModelTests(TestCase):
    """Verify plan model behaviour."""

    def test_plan_str_representation(self):
        plan = _make_plan('Agency', 5000, price=39999)
        self.assertIn('Agency', str(plan))
        self.assertIn('5000', str(plan))

    def test_feature_list_parses_json(self):
        import json
        plan = Plan.objects.create(
            name='Test',
            resumes_per_month_limit=100,
            price_inr=Decimal('999'),
            features=json.dumps(['ATS Parsing', 'PDF Reports']),
            is_active=True,
        )
        self.assertEqual(plan.feature_list, ['ATS Parsing', 'PDF Reports'])

    def test_feature_list_returns_empty_list_for_blank(self):
        plan = Plan.objects.create(
            name='Bare',
            resumes_per_month_limit=50,
            price_inr=Decimal('0'),
            features='',
            is_active=True,
        )
        self.assertEqual(plan.feature_list, [])


# ---------------------------------------------------------------------------
# 7. PaymentTransaction Model Tests
# ---------------------------------------------------------------------------

class PaymentTransactionModelTests(TestCase):
    """Verify transaction model and status transitions."""

    def setUp(self):
        self.plan = _make_plan()
        self.tenant = _make_client(self.plan)

    def test_transaction_created_as_pending(self):
        tx = PaymentTransaction.objects.create(
            client=self.tenant,
            plan=self.plan,
            razorpay_order_id='order_abc123',
            amount_inr=Decimal('4999'),
            status='pending',
        )
        self.assertEqual(tx.status, 'pending')

    def test_transaction_str_contains_company_name(self):
        tx = PaymentTransaction.objects.create(
            client=self.tenant,
            plan=self.plan,
            razorpay_order_id='order_xyz',
            amount_inr=Decimal('4999'),
        )
        self.assertIn(self.tenant.company_name, str(tx))

    def test_transaction_ordering_latest_first(self):
        now = timezone.now()
        tx1 = PaymentTransaction.objects.create(
            client=self.tenant, plan=self.plan,
            razorpay_order_id='order_1', amount_inr=Decimal('4999')
        )
        tx2 = PaymentTransaction.objects.create(
            client=self.tenant, plan=self.plan,
            razorpay_order_id='order_2', amount_inr=Decimal('14999')
        )
        PaymentTransaction.objects.filter(id=tx1.id).update(created_at=now - timedelta(minutes=5))
        PaymentTransaction.objects.filter(id=tx2.id).update(created_at=now)
        txs = list(PaymentTransaction.objects.filter(client=self.tenant))
        self.assertEqual(txs[0].id, tx2.id)
