"""
ResumeScan AI — Billing URLs
"""
from django.urls import path
from billing import views

urlpatterns = [
    path('', views.pricing_view, name='billing_pricing'),
    path('checkout/<uuid:plan_id>/', views.checkout_view, name='billing_checkout'),
    path('webhook/', views.webhook_view, name='billing_webhook'),
    path('usage/', views.usage_view, name='billing_usage'),
]
