"""
ResumeScan AI — Core App URLs
"""
from django.urls import path
from core import views

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('settings/', views.settings_view, name='settings'),
    path('team/', views.team_view, name='team'),
]
