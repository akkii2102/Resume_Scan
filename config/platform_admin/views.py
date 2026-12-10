"""
ResumeScan AI — Platform Admin Views (Shopify-Style Control Portal)
Allows Super Admins to configure business logic, pricing, email templates,
feature flags, and client accounts without redeploying code.
"""
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Sum
from core.decorators import admin_required
from core.models import Client
from billing.models import Plan
from screening.models import Batch, Candidate
from platform_admin.models import Setting


@admin_required
def admin_dashboard_view(request):
    """
    Master overview and telemetry for platform owners.
    """
    clients = Client.objects.all().select_related('plan').order_by('-created_at')
    total_clients = clients.count()
    active_subscriptions = clients.filter(status='active').count()
    suspended_clients = clients.filter(status__in=['suspended', 'trial']).count()

    # Telemetry
    total_resumes_scanned = Client.objects.aggregate(total=Sum('resumes_scanned_this_month'))['total'] or 0
    total_batches = Batch.objects.count()

    # Calculate MRR
    active_plans = clients.filter(status='active', plan__isnull=False).values_list('plan__price_inr', flat=True)
    mrr = sum(active_plans) if active_plans else Decimal('0.00')

    recent_clients = clients[:8]

    context = {
        'total_clients': total_clients,
        'active_subscriptions': active_subscriptions,
        'suspended_clients': suspended_clients,
        'total_resumes_scanned': f"{total_resumes_scanned:,}",
        'mrr': f"{mrr:,.2f}",
        'clients': recent_clients,
        'total_batches': total_batches,
    }
    return render(request, 'admin_portal/dashboard.html', context)


@admin_required
def admin_plans_view(request):
    """
    Shopify-style plan and pricing tier editor.
    """
    plans = Plan.objects.prefetch_related('clients').order_by('sort_order', 'price_inr')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create':
            name = request.POST.get('name', '').strip()
            price = request.POST.get('price_inr', '0').strip()
            limit = request.POST.get('resumes_per_month_limit', '100').strip()
            features = request.POST.get('features', '').strip()

            if name and price and limit:
                Plan.objects.create(
                    name=name,
                    price_inr=Decimal(price),
                    resumes_per_month_limit=int(limit),
                    features=features or '[]',
                    is_active=True
                )
                messages.success(request, f"Plan '{name}' successfully created.")

        elif action == 'edit':
            plan_id = request.POST.get('plan_id')
            plan = get_object_or_404(Plan, id=plan_id)
            plan.name = request.POST.get('name', plan.name).strip()
            plan.price_inr = Decimal(request.POST.get('price_inr', str(plan.price_inr)))
            plan.resumes_per_month_limit = int(request.POST.get('resumes_per_month_limit', str(plan.resumes_per_month_limit)))
            plan.features = request.POST.get('features', plan.features).strip()
            plan.is_active = request.POST.get('is_active') in ('on', 'true', '1')
            plan.is_featured = request.POST.get('is_featured') in ('on', 'true', '1')
            plan.save()
            messages.success(request, f"Plan '{plan.name}' updated.")

        elif action == 'delete':
            plan_id = request.POST.get('plan_id')
            plan = get_object_or_404(Plan, id=plan_id)
            if plan.clients.exists():
                messages.error(request, f"Cannot delete plan '{plan.name}' because {plan.clients.count()} company/companies are subscribed to it. Deactivate it instead.")
            else:
                plan.delete()
                messages.success(request, f"Plan '{plan.name}' deleted.")

        return redirect('admin_plans')

    return render(request, 'admin_portal/plans.html', {'plans': plans})


@admin_required
def admin_plans_add_view(request):
    """Handles direct POST to add a new subscription plan."""
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        price = request.POST.get('price_inr', '0').strip()
        limit = request.POST.get('resumes_per_month_limit', '100').strip()
        is_active = 'is_active' in request.POST

        if name and price and limit:
            Plan.objects.create(
                name=name,
                price_inr=Decimal(price),
                resumes_per_month_limit=int(limit),
                is_active=is_active
            )
            messages.success(request, f"Plan '{name}' created successfully.")
        else:
            messages.error(request, "All plan fields are required.")
    return redirect('admin_plans')


@admin_required
def admin_plans_edit_view(request, plan_id):
    """Handles POST to edit an existing plan."""
    plan = get_object_or_404(Plan, id=plan_id)
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        price = request.POST.get('price_inr', '').strip()
        limit = request.POST.get('resumes_per_month_limit', '').strip()
        is_active = 'is_active' in request.POST

        if name and price and limit:
            plan.name = name
            plan.price_inr = Decimal(price)
            plan.resumes_per_month_limit = int(limit)
            plan.is_active = is_active
            plan.save()
            messages.success(request, f"Plan '{plan.name}' updated successfully.")
        else:
            messages.error(request, "Failed to update plan. Incomplete data.")
    return redirect('admin_plans')


@admin_required
def admin_plans_toggle_view(request, plan_id):
    """Toggles active/inactive status of a plan."""
    plan = get_object_or_404(Plan, id=plan_id)
    if request.method == 'POST':
        plan.is_active = 'is_active' in request.POST or not plan.is_active
        plan.save()
        status_text = "activated" if plan.is_active else "deactivated"
        messages.success(request, f"Plan '{plan.name}' {status_text}.")
    return redirect('admin_plans')


@admin_required
def admin_plans_delete_view(request, plan_id):
    """Safely deletes plan only if no companies are subscribed."""
    plan = get_object_or_404(Plan, id=plan_id)
    if request.method == 'POST':
        if plan.clients.exists():
            messages.error(
                request,
                f"Cannot delete '{plan.name}' because {plan.clients.count()} company/companies are currently subscribed. Deactivate it instead."
            )
        else:
            plan_name = plan.name
            plan.delete()
            messages.success(request, f"Plan '{plan_name}' has been safely deleted.")
    return redirect('admin_plans')


@admin_required
def admin_clients_view(request):
    """
    Tenant management and account suspension/activation.
    Zero-retention strictly maintained: Super Admin cannot see candidate CV details.
    """
    clients = Client.objects.all().select_related('plan').order_by('-created_at')
    plans = Plan.objects.filter(is_active=True).order_by('sort_order', 'price_inr')
    query = request.GET.get('q', '').strip()
    if query:
        clients = clients.filter(company_name__icontains=query)

    context = {
        'clients': clients,
        'plans': plans,
        'search_query': query,
    }
    return render(request, 'admin_portal/clients.html', context)


@admin_required
def admin_toggle_client_view(request, client_id):
    """
    One-click client account suspension or reactivation.
    """
    client = get_object_or_404(Client, id=client_id)
    if client.status == 'active':
        client.status = 'suspended'
        messages.warning(request, f"Company '{client.company_name}' has been suspended.")
    else:
        client.status = 'active'
        messages.success(request, f"Company '{client.company_name}' has been activated.")
    client.save()
    return redirect('admin_clients')


@admin_required
def admin_change_client_plan_view(request, client_id):
    """
    Super Admin action to reassign/change a company's subscription plan directly.
    """
    client = get_object_or_404(Client, id=client_id)
    if request.method == 'POST':
        plan_id = request.POST.get('plan_id')
        new_plan = get_object_or_404(Plan, id=plan_id)
        old_plan_name = client.plan.name if client.plan else "None"
        client.plan = new_plan
        client.save()
        messages.success(
            request,
            f"Successfully updated subscription for '{client.company_name}' from {old_plan_name} to {new_plan.name}."
        )
    return redirect('admin_clients')


@admin_required
def admin_email_templates_view(request):
    """
    Dynamic email template editor (e.g. rejection emails, welcome, renewal reminders).
    """
    default_rejection = (
        "Dear {{candidate_name}},\n\n"
        "Thank you for your interest in the position at {{company_name}}.\n\n"
        "After careful evaluation against our current requirements, we have decided to pursue other candidates whose profiles more closely match our needs at this time.\n\n"
        "We wish you every success in your ongoing job search.\n\n"
        "Best regards,\n"
        "Talent Acquisition Team\n"
        "{{company_name}}"
    )

    default_welcome = (
        "Welcome to ResumeScan AI, {{user_name}}!\n\n"
        "Your recruitment workspace for {{company_name}} is now ready.\n"
        "Get started by uploading your first batch of resumes at: {{dashboard_url}}\n\n"
        "Happy hiring!\n"
        "The ResumeScan AI Team"
    )

    default_renewal = (
        "Hi {{user_name}},\n\n"
        "This is a friendly reminder that your subscription plan for {{company_name}} will renew shortly.\n"
        "Your monthly scanning quota will reset automatically on your renewal date.\n\n"
        "Visit {{dashboard_url}} to review your usage or adjust your plan.\n\n"
        "Best regards,\n"
        "ResumeScan AI Billing Team"
    )

    if request.method == 'POST':
        rejection_tpl = request.POST.get('rejection_email_template', '').strip()
        welcome_tpl = request.POST.get('welcome_email_template', '').strip()
        renewal_tpl = request.POST.get('renewal_reminder_template', '').strip()

        if rejection_tpl:
            Setting.set_val('rejection_email_template', rejection_tpl, 'Standard Candidate Rejection Email', 'string')
        if welcome_tpl:
            Setting.set_val('welcome_email_template', welcome_tpl, 'Recruiter Welcome Email', 'string')
        if renewal_tpl:
            Setting.set_val('renewal_reminder_template', renewal_tpl, 'Subscription Renewal Reminder Email', 'string')

        messages.success(request, "Email templates saved successfully.")
        return redirect('admin_templates')

    rejection_template = Setting.get_val('rejection_email_template', default_rejection)
    welcome_template = Setting.get_val('welcome_email_template', default_welcome)
    renewal_template = Setting.get_val('renewal_reminder_template', default_renewal)

    context = {
        'rejection_template': rejection_template,
        'welcome_template': welcome_template,
        'renewal_template': renewal_template,
    }
    return render(request, 'admin_portal/email_templates.html', context)


@admin_required
def admin_email_templates_save_view(request):
    """
    Handles single template save form posts.
    """
    if request.method == 'POST':
        template_key = request.POST.get('template_key', '').strip()
        template_value = request.POST.get('template_value', '').strip()

        if template_key and template_value:
            descriptions = {
                'rejection_email_template': 'Standard Candidate Rejection Email',
                'welcome_email_template': 'Recruiter Welcome Email',
                'renewal_reminder_template': 'Subscription Renewal Reminder Email',
            }
            desc = descriptions.get(template_key, 'Custom Email Template')
            Setting.set_val(template_key, template_value, desc, 'string')
            messages.success(request, f"Template '{template_key}' saved successfully.")
        else:
            messages.error(request, "Template key and content cannot be empty.")
    return redirect('admin_templates')


@admin_required
def admin_settings_view(request):
    """
    Global platform feature flags and system switches.
    """
    if request.method == 'POST':
        enable_auto_rejections = 'enable_auto_rejections' in request.POST
        enable_pdf_reports = 'enable_pdf_reports' in request.POST
        maintenance_mode = 'maintenance_mode' in request.POST
        max_batch_size = request.POST.get('max_batch_size', '100').strip()

        Setting.set_val('enable_auto_rejections', 'true' if enable_auto_rejections else 'false', 'Auto rejection dispatch allowed', 'boolean')
        Setting.set_val('enable_pdf_reports', 'true' if enable_pdf_reports else 'false', 'PDF download enabled', 'boolean')
        Setting.set_val('maintenance_mode', 'true' if maintenance_mode else 'false', 'Platform maintenance mode', 'boolean')
        Setting.set_val('max_batch_size', max_batch_size, 'Maximum resumes per upload batch', 'integer')

        messages.success(request, "Platform feature flags and settings updated.")
        return redirect('admin_settings')

    context = {
        'enable_auto_rejections': Setting.get_val('enable_auto_rejections', False),
        'enable_pdf_reports': Setting.get_val('enable_pdf_reports', True),
        'maintenance_mode': Setting.get_val('maintenance_mode', False),
        'max_batch_size': Setting.get_val('max_batch_size', 100),
    }
    return render(request, 'admin_portal/settings.html', context)
