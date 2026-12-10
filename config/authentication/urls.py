"""
ResumeScan AI — Authentication URLs
Supports /register/, /signup/, /login/, /logout/, and platform admin authentication.
"""
from django.urls import path
from authentication import views

urlpatterns = [
    path('register/', views.signup_view, name='register'),
    path('signup/', views.signup_view, name='signup'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('platform-control/login/', views.admin_login_view, name='admin_login'),
    path('platform-control/logout/', views.admin_logout_view, name='admin_logout'),
]
