"""
ResumeScan AI — Communication URLs
"""
from django.urls import path
from communication import views

urlpatterns = [
    path('send-rejections/<uuid:batch_id>/', views.send_rejections_view, name='send_rejections'),
]

