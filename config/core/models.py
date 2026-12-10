"""
ResumeScan AI — Core Models
Defines Client (tenant), User (recruiter/superuser), and legacy AdminUser records,
and the multi-tenant query infrastructure.
"""
import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.contrib.auth.hashers import make_password, check_password as django_check_password


# =============================================================
# MULTI-TENANT QUERY INFRASTRUCTURE
# =============================================================

class TenantQuerySet(models.QuerySet):
    """QuerySet that supports tenant-scoped filtering."""

    def for_tenant(self, client):
        """Filter records belonging to a specific tenant (client)."""
        return self.filter(client=client)


class TenantManager(models.Manager):
    """Manager that provides tenant-scoped queries."""

    def get_queryset(self):
        return TenantQuerySet(self.model, using=self._db)

    def for_tenant(self, client):
        """Return only records belonging to the given client."""
        return self.get_queryset().for_tenant(client)


# =============================================================
# CLIENT (TENANT) MODEL
# =============================================================

class Client(models.Model):
    """
    Represents a company/organization that uses ResumeScan AI.
    This is the tenant boundary — all data is scoped to a Client.
    """

    STATUS_CHOICES = [
        ('active', 'Active'),
        ('suspended', 'Suspended'),
        ('trial', 'Trial'),
        ('cancelled', 'Cancelled'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company_name = models.CharField(max_length=255)
    plan = models.ForeignKey(
        'billing.Plan',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='clients',
    )
    resumes_scanned_this_month = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='trial')
    api_key_hash = models.CharField(max_length=255, blank=True, null=True)
    current_period_start = models.DateTimeField(auto_now_add=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.company_name

    @property
    def monthly_limit(self):
        """Return the monthly resume scanning limit from the plan."""
        if self.plan:
            return self.plan.resumes_per_month_limit
        return 50  # Default trial limit

    @property
    def usage_percentage(self):
        """Return the percentage of monthly quota used."""
        limit = self.monthly_limit
        if limit == 0:
            return 100
        return round((self.resumes_scanned_this_month / limit) * 100, 1)

    def can_scan(self, num_resumes):
        """Check if the client can scan the given number of resumes."""
        if self.status not in ('active', 'trial'):
            return False, "Your account is currently inactive or suspended. Please contact support."
        limit = self.monthly_limit
        used = self.resumes_scanned_this_month
        if (used + num_resumes) > limit:
            return False, (
                f"Upload exceeds your monthly quota ({used}/{limit} used). "
                f"Please upgrade your plan."
            )
        return True, ""


# =============================================================
# USER MANAGER
# =============================================================

class UserManager(BaseUserManager):
    """Custom user manager that uses email as the unique identifier."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email address is required.')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        return self.create_user(email, password, **extra_fields)


# =============================================================
# USER MODEL (RECRUITER / COMPANY TEAM MEMBER)
# =============================================================

class User(AbstractUser):
    """
    Custom user model for recruiters and company team members.
    Uses email as the primary identifier instead of username.
    """

    ROLE_CHOICES = [
        ('owner', 'Company Owner'),
        ('recruiter', 'Recruiter'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name='users',
        null=True,
        blank=True,
    )
    email = models.EmailField(unique=True)
    username = models.CharField(max_length=150, blank=True, null=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='recruiter')
    phone = models.CharField(max_length=50, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name']

    objects = UserManager()

    class Meta:
        swappable = 'AUTH_USER_MODEL'

    def __str__(self):
        return f"{self.get_full_name()} ({self.email})"

    @property
    def display_name(self):
        """Return the user's full name or email."""
        name = self.get_full_name()
        return name if name.strip() else self.email


# =============================================================
# ADMIN USER MODEL (SUPER ADMIN — PLATFORM OWNER)
# =============================================================

class AdminUser(models.Model):
    """
    Legacy platform administrator credential record.
    Platform access is authenticated through active Django superusers instead.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    password_hash = models.CharField(max_length=128)
    name = models.CharField(max_length=150)
    is_superadmin = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Platform Admin'
        verbose_name_plural = 'Platform Admins'

    def __str__(self):
        return f"{self.name} ({self.email})"

    def set_password(self, raw_password):
        """Hash and store a password."""
        self.password_hash = make_password(raw_password)

    def check_password(self, raw_password):
        """Verify a password against the stored hash."""
        return django_check_password(raw_password, self.password_hash)
