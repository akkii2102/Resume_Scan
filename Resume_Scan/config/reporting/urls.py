"""
ResumeScan AI — Reporting URLs
"""
from django.urls import path
from reporting import views

urlpatterns = [
    path('', views.reports_dashboard_view, name='reports'),
    path('excel/<uuid:batch_id>/', views.download_excel_view, name='download_excel'),
    path('pdf/<uuid:batch_id>/', views.download_pdf_view, name='download_pdf'),
]
