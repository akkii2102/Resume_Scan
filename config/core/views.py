"""
ResumeScan AI — Core Views
Home page, health-check endpoint, recruiter dashboard, and settings.
"""
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.db import connection
from django.contrib import messages
from core.decorators import is_recruiter, tenant_required
from screening.models import Batch, Candidate


def home_view(request):
    """
    Public home page / landing page for ResumeScan AI.
    Redirects authenticated recruiters straight to their dashboard.
    """
    if is_recruiter(request.user):
        return redirect('dashboard')
    return render(request, 'home.html')


def health_check_view(request):
    """
    System health-check endpoint for container orchestration and uptime monitoring.
    Verifies operational status and database connectivity.
    """
    db_status = "connected"
    http_status = 200

    try:
        connection.ensure_connection()
    except Exception as exc:
        db_status = f"unhealthy: {str(exc)}"
        http_status = 503

    payload = {
        "status": "healthy" if http_status == 200 else "degraded",
        "service": "ResumeScan AI",
        "database": db_status,
        "version": "1.0.0",
        "zero_retention_mode": True,
    }
    return JsonResponse(payload, status=http_status)


@login_required
@tenant_required
def dashboard_view(request):
    """
    Main recruiter dashboard view.
    Displays scoped analytics and recent batches for the authenticated tenant.
    """
    tenant = request.tenant

    # Aggregate tenant-scoped statistics
    batches = Batch.objects.for_tenant(tenant).order_by('-created_at')
    total_batches = batches.count()
    recent_batches = batches[:5]

    # Candidate statistics
    candidates = Candidate.objects.for_tenant(tenant)
    total_candidates_all_time = candidates.count()
    total_scanned = tenant.resumes_scanned_this_month
    total_selected = candidates.filter(status='Selected').count()
    total_rejected = candidates.filter(status='Rejected').count()
    total_needs_review = candidates.filter(status='Needs Review').count()

    # Calculate distribution percentages for charts
    total_scored = total_selected + total_rejected + total_needs_review
    selected_pct = round((total_selected / total_scored * 100), 1) if total_scored > 0 else 0
    rejected_pct = round((total_rejected / total_scored * 100), 1) if total_scored > 0 else 0
    needs_review_pct = round((total_needs_review / total_scored * 100), 1) if total_scored > 0 else 0

    context = {
        'client': tenant,
        'tenant': tenant,
        'recent_batches': recent_batches,
        'batches': batches,
        'total_batches': total_batches,
        'total_resumes': total_candidates_all_time,
        'total_scanned': total_scanned,
        'total_selected': total_selected,
        'total_rejected': total_rejected,
        'total_needs_review': total_needs_review,
        'selected_pct': selected_pct,
        'rejected_pct': rejected_pct,
        'needs_review_pct': needs_review_pct,
    }
    return render(request, 'client/dashboard.html', context)


@login_required
@tenant_required
def team_view(request):
    """
    Team management view for company recruiters and hiring managers.
    Scoped strictly to the authenticated tenant.
    """
    from core.models import User
    tenant = request.tenant

    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        role = request.POST.get('role', 'recruiter').strip()
        password = request.POST.get('password', '').strip()

        if not email or '@' not in email:
            messages.error(request, "Please provide a valid work email address.")
        elif User.objects.filter(email=email).exists():
            messages.error(request, f"User with email '{email}' already exists.")
        elif not password or len(password) < 8:
            messages.error(request, "Temporary password must be at least 8 characters.")
        else:
            User.objects.create_user(
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                role=role if role in ('owner', 'recruiter') else 'recruiter',
                client=tenant
            )
            messages.success(request, f"Successfully invited {first_name or email} to your recruitment team.")
            return redirect('team')

    team_members = User.objects.filter(client=tenant).order_by('-date_joined')

    context = {
        'client': tenant,
        'tenant': tenant,
        'team_members': team_members,
        'total_members': team_members.count(),
    }
    return render(request, 'client/team.html', context)


@login_required
@tenant_required
def settings_view(request):
    """
    Company profile and recruiter settings view.
    """
    tenant = request.tenant

    if request.method == 'POST':
        company_name = request.POST.get('company_name', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()

        if company_name:
            tenant.company_name = company_name
            tenant.save()

        user = request.user
        if first_name:
            user.first_name = first_name
        if last_name:
            user.last_name = last_name
        user.save()

        messages.success(request, "Account settings updated successfully.")
        return redirect('settings')

    context = {
        'client': tenant,
        'tenant': tenant,
    }
    return render(request, 'client/settings.html', context)
