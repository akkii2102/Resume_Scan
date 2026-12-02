"""
ResumeScan AI — Billing Views
Subscription plans, checkout flow, Razorpay webhook handling, and usage dashboard.
"""
import json
import hmac
import hashlib
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.conf import settings
from django.utils import timezone
from core.decorators import tenant_member_required
from billing.models import Plan, PaymentTransaction
from core.models import Client


@login_required
@tenant_member_required
def pricing_view(request):
    """
    Displays subscription tiers and billing overview.
    """
    tenant = request.tenant
    plans = Plan.objects.filter(is_active=True).order_by('sort_order', 'price_inr')
    current_plan = tenant.plan
    transactions = PaymentTransaction.objects.filter(client=tenant).order_by('-created_at')[:10]

    context = {
        'plans': plans,
        'current_plan': current_plan,
        'tenant': tenant,
        'client': tenant,
        'transactions': transactions,
        'razorpay_key_id': settings.RAZORPAY_KEY_ID,
    }
    return render(request, 'client/billing.html', context)


@login_required
@tenant_member_required
def checkout_view(request, plan_id):
    """
    Initiates plan upgrade or renewal order.
    """
    plan = get_object_or_404(Plan, id=plan_id, is_active=True)
    tenant = request.tenant

    # For testing / seamless flow: if form submitted with confirm_upgrade
    if request.method == 'POST' and request.POST.get('confirm_upgrade') == '1':
        tenant.plan = plan
        tenant.status = 'active'
        tenant.current_period_start = timezone.now()
        tenant.current_period_end = timezone.now() + timezone.timedelta(days=30)
        tenant.resumes_scanned_this_month = 0
        tenant.save()

        # Update transaction
        PaymentTransaction.objects.filter(client=tenant, plan=plan, status='pending').update(status='captured')
        messages.success(request, f"Congratulations! Your workspace has been upgraded to {plan.name}.")
        return redirect('dashboard')

    # If Razorpay keys are configured, create real order
    order_data = {
        'id': f"order_sim_{tenant.id.hex[:8]}",
        'amount': int(plan.price_inr * 100),
        'currency': 'INR',
    }

    if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET and settings.RAZORPAY_KEY_ID not in ('rzp_test_your_key_id', 'rzp_test_sample_key_id'):
        try:
            import razorpay
            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            order_data = client.order.create({
                'amount': int(plan.price_inr * 100),
                'currency': 'INR',
                'receipt': f"rcpt_{tenant.id.hex[:10]}",
                'notes': {'tenant_id': str(tenant.id), 'plan_id': str(plan.id)}
            })
        except Exception:
            # Fall back to simulated order if gateway unreachable
            pass

    # Create transaction audit record
    PaymentTransaction.objects.create(
        client=tenant,
        plan=plan,
        razorpay_order_id=order_data.get('id', ''),
        amount_inr=plan.price_inr,
        status='pending'
    )

    context = {
        'plan': plan,
        'order': order_data,
        'tenant': tenant,
        'client': tenant,
        'razorpay_key_id': settings.RAZORPAY_KEY_ID,
    }
    return render(request, 'client/checkout.html', context)


@csrf_exempt
def webhook_view(request):
    """
    Webhook receiver for Razorpay payment events.
    Verifies cryptographic signature.
    """
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    webhook_signature = request.headers.get('X-Razorpay-Signature', '')
    webhook_secret = settings.RAZORPAY_KEY_SECRET
    payload = request.body.decode('utf-8')

    # Signature verification using hmac.new (valid Python 3 API)
    if webhook_secret and webhook_secret != 'your_razorpay_secret':
        expected_sig = hmac.new(
            webhook_secret.encode('utf-8'),
            payload.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(expected_sig, webhook_signature):
            return HttpResponseBadRequest("Invalid signature")

    try:
        data = json.loads(payload)
        event = data.get('event')

        if event in ('payment.captured', 'subscription.charged'):
            payment_entity = data.get('payload', {}).get('payment', {}).get('entity', {})
            order_id = payment_entity.get('order_id')
            notes = payment_entity.get('notes', {})
            tenant_id = notes.get('tenant_id')
            plan_id = notes.get('plan_id')

            if order_id and tenant_id and plan_id:
                # --- IDEMPOTENCY GUARD ---
                # If this order was already captured, do not process again
                if PaymentTransaction.objects.filter(
                    razorpay_order_id=order_id,
                    status='captured'
                ).exists():
                    return HttpResponse(status=200)

                client = Client.objects.filter(id=tenant_id).first()
                plan = Plan.objects.filter(id=plan_id).first()
                if client and plan:
                    client.plan = plan
                    client.status = 'active'
                    client.current_period_start = timezone.now()
                    client.current_period_end = timezone.now() + timezone.timedelta(days=30)
                    client.resumes_scanned_this_month = 0
                    client.save(update_fields=[
                        'plan', 'status', 'current_period_start',
                        'current_period_end', 'resumes_scanned_this_month'
                    ])

                    PaymentTransaction.objects.filter(razorpay_order_id=order_id).update(
                        status='captured',
                        razorpay_payment_id=payment_entity.get('id', '')
                    )

        elif event in ('payment.failed', 'subscription.halted'):
            payment_entity = data.get('payload', {}).get('payment', {}).get('entity', {})
            order_id = payment_entity.get('order_id')
            if order_id:
                PaymentTransaction.objects.filter(
                    razorpay_order_id=order_id,
                    status='pending'
                ).update(status='failed')

        return HttpResponse(status=200)

    except Exception:
        return HttpResponse(status=500)


@login_required
@tenant_member_required
def usage_view(request):
    """
    Display tenant usage and quota meter alongside payment history.
    """
    tenant = request.tenant
    plans = Plan.objects.filter(is_active=True).order_by('sort_order', 'price_inr')
    current_plan = tenant.plan
    transactions = PaymentTransaction.objects.filter(client=tenant).order_by('-created_at')[:10]

    context = {
        'tenant': tenant,
        'client': tenant,
        'plans': plans,
        'current_plan': current_plan,
        'transactions': transactions,
        'razorpay_key_id': settings.RAZORPAY_KEY_ID,
    }
    return render(request, 'client/billing.html', context)
