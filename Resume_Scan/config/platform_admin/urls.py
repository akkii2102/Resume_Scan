"""
ResumeScan AI — Platform Admin URLs
Segregated routing at /platform-control/
"""
from django.urls import path
from platform_admin import views

urlpatterns = [
    path('', views.admin_dashboard_view, name='admin_dashboard'),
    path('plans/', views.admin_plans_view, name='admin_plans'),
    path('plans/add/', views.admin_plans_add_view, name='admin_plans_add'),
    path('plans/<uuid:plan_id>/edit/', views.admin_plans_edit_view, name='admin_plans_edit'),
    path('plans/<uuid:plan_id>/toggle/', views.admin_plans_toggle_view, name='admin_plans_toggle'),
    path('plans/<uuid:plan_id>/delete/', views.admin_plans_delete_view, name='admin_plans_delete'),
    path('clients/', views.admin_clients_view, name='admin_clients'),
    path('clients/<uuid:client_id>/toggle/', views.admin_toggle_client_view, name='admin_toggle_client'),
    path('clients/<uuid:client_id>/toggle-status/', views.admin_toggle_client_view, name='admin_toggle_client_alt'),
    path('clients/<uuid:client_id>/change-plan/', views.admin_change_client_plan_view, name='admin_change_client_plan'),
    path('templates/', views.admin_email_templates_view, name='admin_templates'),
    path('templates/save/', views.admin_email_templates_save_view, name='admin_templates_save'),
    path('settings/', views.admin_settings_view, name='admin_settings'),
]
