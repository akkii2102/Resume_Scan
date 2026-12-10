"""
ResumeScan AI — Authentication Forms
Handles recruiter tenant registration, user login, and super admin login.
"""
from django import forms
from django.core.exceptions import ValidationError
from core.models import User, Client


class CompanyRegistrationForm(forms.Form):
    """
    Onboarding form for recruitment companies and staffing agencies.
    Provisions a new Client tenant and its primary Owner user.
    Supports either 'full_name' or 'first_name'/'last_name',
    and both 'confirm_password' and 'password_confirm'.
    """
    company_name = forms.CharField(
        max_length=255,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Apex Talent Solutions',
            'required': True,
        })
    )
    first_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Jane',
        })
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Doe',
        })
    )
    full_name = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Jane Doe',
        })
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'jane@apextalent.com',
            'required': True,
        })
    )
    password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Minimum 8 characters',
            'required': True,
        })
    )
    password_confirm = forms.CharField(
        min_length=8,
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Re-enter your password',
        })
    )
    confirm_password = forms.CharField(
        min_length=8,
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Re-enter your password',
        })
    )

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        password_confirm = cleaned_data.get('confirm_password') or cleaned_data.get('password_confirm')

        if password and password_confirm and password != password_confirm:
            raise ValidationError("Passwords do not match. Please verify and try again.")

        # Resolve first/last name
        first_name = cleaned_data.get('first_name', '').strip()
        last_name = cleaned_data.get('last_name', '').strip()
        full_name = cleaned_data.get('full_name', '').strip()

        if not first_name and full_name:
            parts = full_name.split(' ', 1)
            cleaned_data['first_name'] = parts[0]
            cleaned_data['last_name'] = parts[1] if len(parts) > 1 else ''
        elif not first_name:
            cleaned_data['first_name'] = 'Recruiter'

        return cleaned_data


class LoginForm(forms.Form):
    """
    Recruiter sign-in form.
    """
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'you@company.com',
            'required': True,
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'required': True,
        })
    )


class AdminLoginForm(forms.Form):
    """
    Platform Super Admin authentication form.
    Segregated from recruiter accounts.
    """
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'admin@platform.resumescan.ai',
            'required': True,
            'style': 'background: #0f172a; border-color: #334155; color: #f8fafc;',
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'required': True,
            'style': 'background: #0f172a; border-color: #334155; color: #f8fafc;',
        })
    )
