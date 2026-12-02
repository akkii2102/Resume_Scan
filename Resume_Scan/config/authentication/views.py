"""
ResumeScan AI — Authentication Views
Recruiter onboarding, recruiter session login/logout, and platform admin authentication.
"""
from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib import messages
from core.decorators import is_platform_superuser, is_recruiter
from core.models import User, Client
from billing.models import Plan
from authentication.forms import CompanyRegistrationForm, LoginForm, AdminLoginForm


def _authenticated_redirect(request):
    if is_platform_superuser(request.user):
        return redirect('admin_dashboard')
    if is_recruiter(request.user):
        return redirect('dashboard')
    return None


def signup_view(request):
    """
    Recruiter registration view.
    Creates a new Client (tenant) with default Starter/Trial plan,
    creates the primary Owner user, authenticates them, and redirects to dashboard.
    """
    authenticated_redirect = _authenticated_redirect(request)
    if authenticated_redirect:
        return authenticated_redirect

    if request.method == 'POST':
        form = CompanyRegistrationForm(request.POST)
        if form.is_valid():
            company_name = form.cleaned_data['company_name']
            first_name = form.cleaned_data['first_name']
            last_name = form.cleaned_data['last_name']
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']

            # Find or assign default Starter plan
            starter_plan = Plan.objects.filter(is_active=True).order_by('price_inr').first()

            # Create tenant
            client = Client.objects.create(
                company_name=company_name,
                plan=starter_plan,
                status='trial',
                resumes_scanned_this_month=0
            )

            # Create primary owner user
            user = User.objects.create_user(
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                client=client,
                role='owner',
                is_active=True
            )

            # Authenticate and start session
            logout(request)
            login(request, user)
            messages.success(request, f"Welcome to ResumeScan AI, {first_name}! Your company account has been created.")
            return redirect('dashboard')
    else:
        form = CompanyRegistrationForm()

    return render(request, 'auth/signup.html', {'form': form})


def login_view(request):
    """
    Recruiter sign-in view.
    Authenticates by email and password.
    """
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email'].strip().lower()
            password = form.cleaned_data['password']

            # Django's authenticate with email as USERNAME_FIELD
            user = authenticate(request, username=email, password=password)
            if user is not None:
                if is_recruiter(user):
                    logout(request)
                    login(request, user)
                    messages.success(request, f"Welcome back, {user.first_name or user.email}!")
                    return redirect('dashboard')
                if user.is_active:
                    messages.error(
                        request,
                        "This account is not authorized for recruiter access. "
                        "Please use the appropriate sign-in page."
                    )
                else:
                    messages.error(request, "Your account has been deactivated. Please contact support.")
            else:
                messages.error(request, "Invalid email or password. Please try again.")
    else:
        form = LoginForm()

    return render(request, 'auth/login.html', {'form': form})


def logout_view(request):
    """
    Recruiter logout view.
    """
    logout(request)
    messages.info(request, "You have been logged out securely.")
    return redirect('login')


def admin_login_view(request):
    """
    Segregated platform Super Admin login using Django's authenticated user.
    """
    if request.method == 'POST':
        form = AdminLoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email'].strip().lower()
            password = form.cleaned_data['password']

            django_user = authenticate(request, username=email, password=password)
            if django_user and is_platform_superuser(django_user):
                logout(request)
                login(request, django_user)
                messages.success(request, "Authenticated as Superuser.")
                return redirect('admin_dashboard')

            if django_user is not None and django_user.is_active:
                messages.error(
                    request,
                    "This account is not authorized for Platform Control. "
                    "An active superuser account is required."
                )
            else:
                messages.error(request, "Invalid platform administrator credentials.")
    else:
        form = AdminLoginForm()

    return render(request, 'admin_portal/login.html', {'form': form})


def admin_logout_view(request):
    """
    Super Admin logout.
    """
    logout(request)
    messages.info(request, "Super Admin session terminated.")
    return redirect('admin_login')
