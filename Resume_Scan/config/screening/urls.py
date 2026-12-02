"""
ResumeScan AI — Screening URLs
"""
from django.urls import path
from screening import views

urlpatterns = [
    path('new/', views.new_batch_view, name='new_batch'),
    path('', views.batch_history_view, name='batch_history'),
    path('<uuid:batch_id>/', views.batch_results_view, name='batch_detail'),
    path('<uuid:batch_id>/results/', views.batch_results_view, name='batch_results'),
    path('<uuid:batch_id>/status/', views.batch_status_api, name='batch_status_api'),
]
