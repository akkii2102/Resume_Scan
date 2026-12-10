"""
ResumeScan AI — Billing Models
Defines subscription plans and payment transaction records.
"""
import uuid
from django.db import models


class Plan(models.Model):
    """
    Subscription tier available to client organizations.
    Can be dynamically edited by Super Admin via platform portal.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    price_inr = models.DecimalField(max_digits=10, decimal_places=2)
    resumes_per_month_limit = models.PositiveIntegerField()
    max_batch_size = models.PositiveIntegerField(default=100)
    features = models.TextField(blank=True, default='[]', help_text="JSON list of feature strings")
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sort_order', 'price_inr']

    def __str__(self):
        return f"{self.name} (₹{self.price_inr:,.0f} / mo — {self.resumes_per_month_limit} resumes)"

    @property
    def feature_list(self):
        """Parse features JSON into a Python list."""
        import json
        try:
            return json.loads(self.features) if self.features else []
        except Exception:
            return [f.strip() for f in self.features.split('\n') if f.strip()]


class PaymentTransaction(models.Model):
    """
    Audit log of billing and Razorpay/Stripe transactions.
    """
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('captured', 'Captured'),
        ('failed', 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey('core.Client', on_delete=models.CASCADE, related_name='payments')
    plan = models.ForeignKey(Plan, on_delete=models.SET_NULL, null=True, blank=True)
    razorpay_order_id = models.CharField(max_length=255, blank=True)
    razorpay_payment_id = models.CharField(max_length=255, blank=True)
    razorpay_signature = models.CharField(max_length=500, blank=True)
    amount_inr = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Payment {self.id} — {self.client.company_name} — ₹{self.amount_inr} ({self.status})"
