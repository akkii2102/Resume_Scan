"""
ResumeScan AI — Security Decorators
Enforces tenant scoping and administrative segregation.
"""
from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages


def is_recruiter(user):
    """Return whether the authenticated user has an active recruiter tenant role."""
    return (
        user.is_authenticated
        and user.is_active
        and not user.is_superuser
        and user.role in ('owner', 'recruiter')
        and user.client_id is not None
    )


def is_platform_superuser(user):
    """Return whether the authenticated user is an active Django superuser."""
    return user.is_authenticated and user.is_active and user.is_superuser


def tenant_member_required(view_func):
    """
    Decorator for views that require an authenticated user belonging to a tenant (Client),
    even if the tenant is currently suspended or past due (e.g. for billing/reactivation).
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')

        if not is_recruiter(request.user):
            messages.error(request, "Access restricted: Recruiter accounts only.")
            return redirect('login')

        tenant = getattr(request, 'tenant', None)
        if not tenant:
            messages.error(request, "Access restricted: No company account linked to your user profile.")
            return redirect('login')

        return view_func(request, *args, **kwargs)
    return _wrapped_view


def tenant_required(view_func):
    """
    Decorator for operational recruiter views (dashboard, batch scan, candidate review).
    Strictly requires an ACTIVE or TRIAL tenant status.
    Suspended or inactive accounts are redirected to the billing page to reactivate.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')

        if not is_recruiter(request.user):
            messages.error(request, "Access restricted: Recruiter accounts only.")
            return redirect('login')

        tenant = getattr(request, 'tenant', None)
        if not tenant:
            messages.error(request, "Access restricted: No company account linked to your user profile.")
            return redirect('login')

        if tenant.status not in ('active', 'trial'):
            messages.error(request, f"Your company account is currently {tenant.status}. Please reactivate your subscription.")
            return redirect('billing_pricing')

        return view_func(request, *args, **kwargs)
    return _wrapped_view


def admin_required(view_func):
    """
    Decorator for platform Super Admin views.
    Authorizes only active Django superusers; session flags are not an authority.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not is_platform_superuser(request.user):
            return redirect('admin_login')
        return view_func(request, *args, **kwargs)
    return _wrapped_view
