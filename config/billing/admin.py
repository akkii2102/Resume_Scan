from django.contrib import admin
from .models import Plan, PaymentTransaction


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ('name', 'price_inr', 'resumes_per_month_limit', 'is_active', 'is_featured', 'sort_order')
    list_editable = ('is_active', 'sort_order')
    search_fields = ('name',)


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    list_display = ('id', 'client', 'plan', 'amount_inr', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('client__company_name', 'razorpay_order_id', 'razorpay_payment_id')
