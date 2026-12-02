"""
ResumeScan AI — Master URL Configuration
Integrates all modular Django applications and routing endpoints.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from core import views as core_views
from reporting import views as reporting_views
from communication import views as comm_views
from screening import views as screening_views

urlpatterns = [
    # Built-in Django Admin
    path('admin/', admin.site.urls),

    # Public Home & Uptime Health Check
    path('', core_views.home_view, name='home'),
    path('health/', core_views.health_check_view, name='health_check'),

    # Authentication (Login, Signup, Logout)
    path('', include('authentication.urls')),

    # Recruiter Dashboard & Account Settings
    path('dashboard/', include('core.urls')),
    path('settings/', core_views.settings_view, name='settings_root'),
    path('team/', core_views.team_view, name='team_root'),

    # Batch Screening workflows
    path('screening/', include('screening.urls')),
    path('batches/', include('screening.urls')),

    # Direct export & rejection actions mapped to batch IDs
    path('batches/<uuid:batch_id>/export/excel/', reporting_views.download_excel_view, name='batch_export_excel'),
    path('batches/<uuid:batch_id>/export/pdf/', reporting_views.download_pdf_view, name='batch_export_pdf'),
    path('batches/<uuid:batch_id>/send-rejections/', comm_views.send_rejections_view, name='batch_send_rejections'),

    # Communication & Rejection Dispatch
    path('communication/', include('communication.urls')),

    # On-demand Reports (Excel & PDF)
    path('reports/', include('reporting.urls')),

    # Billing & Subscription Metering
    path('billing/', include('billing.urls')),

    # Platform Super Admin Control Portal (Segregated)
    path('platform-control/', include('platform_admin.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATICFILES_DIRS[0])
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
