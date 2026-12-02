"""
ResumeScan AI — Authentication & Registration Tests
Verifies /register/, /login/, /logout/, duplicate checks, and session lifecycle.
"""
from django.test import TestCase, Client as HttpClient
from django.urls import reverse
from django.core.management import call_command
from core.models import AdminUser, Client, User
from billing.models import Plan


class AuthenticationTests(TestCase):
    def setUp(self):
        self.http_client = HttpClient()
        self.starter_plan = Plan.objects.create(
            name="Starter Test",
            price_inr=4999.00,
            resumes_per_month_limit=200,
            is_active=True
        )

    def test_recruiter_registration_endpoint(self):
        """Testing registration via /register/ provisions Client and Owner."""
        response = self.http_client.post(reverse('register'), {
            'company_name': 'Acme Staffing Corp',
            'full_name': 'Alice Recruiter',
            'email': 'alice@acmestaffing.com',
            'password': 'SecurePassword123!',
            'confirm_password': 'SecurePassword123!',
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('dashboard'))

        # Verify client and user in DB
        client = Client.objects.filter(company_name='Acme Staffing Corp').first()
        self.assertIsNotNone(client)
        self.assertEqual(client.status, 'trial')
        self.assertEqual(client.plan, self.starter_plan)

        user = User.objects.filter(email='alice@acmestaffing.com').first()
        self.assertIsNotNone(user)
        self.assertEqual(user.role, 'owner')
        self.assertEqual(user.client, client)
        self.assertEqual(user.first_name, 'Alice')
        self.assertEqual(user.last_name, 'Recruiter')

    def test_registration_duplicate_email_rejected(self):
        """Registering with an already existing email is blocked."""
        client = Client.objects.create(company_name='Existing Corp', plan=self.starter_plan)
        User.objects.create_user(
            email='existing@corp.com',
            password='Password123!',
            client=client
        )

        response = self.http_client.post(reverse('register'), {
            'company_name': 'New Corp',
            'full_name': 'New User',
            'email': 'existing@corp.com',
            'password': 'Password123!',
            'confirm_password': 'Password123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An account with this email address already exists")

    def test_registration_password_mismatch_rejected(self):
        """Registering with mismatched passwords returns validation error."""
        response = self.http_client.post(reverse('register'), {
            'company_name': 'New Corp',
            'full_name': 'New User',
            'email': 'new@corp.com',
            'password': 'Password123!',
            'confirm_password': 'DifferentPassword!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Passwords do not match")

    def test_recruiter_login_valid_credentials(self):
        """Logging in with valid credentials creates an authenticated session."""
        client = Client.objects.create(company_name='Beta Corp', plan=self.starter_plan)
        User.objects.create_user(
            email='beta@betacorp.com',
            password='BetaPassword123!',
            client=client
        )

        response = self.http_client.post(reverse('login'), {
            'email': 'beta@betacorp.com',
            'password': 'BetaPassword123!',
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('dashboard'))

    def test_recruiter_login_invalid_password_fails(self):
        """Invalid credentials display an error message."""
        client = Client.objects.create(company_name='Beta Corp', plan=self.starter_plan)
        User.objects.create_user(
            email='beta@betacorp.com',
            password='BetaPassword123!',
            client=client
        )

        response = self.http_client.post(reverse('login'), {
            'email': 'beta@betacorp.com',
            'password': 'WrongPassword!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid email or password")

    def test_recruiter_logout(self):
        """Logging out flushes the session and redirects to login."""
        client = Client.objects.create(company_name='Beta Corp', plan=self.starter_plan)
        user = User.objects.create_user(
            email='beta@betacorp.com',
            password='BetaPassword123!',
            client=client
        )
        self.http_client.login(username='beta@betacorp.com', password='BetaPassword123!')

        response = self.http_client.get(reverse('logout'))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('login'))

    def test_platform_admin_login(self):
        """A Django superuser authenticates at /platform-control/login/."""
        admin = User.objects.create_superuser(
            email='admin@platform.ai',
            password='AdminMasterKey123!',
            first_name='Platform',
        )

        response = self.http_client.post(reverse('admin_login'), {
            'email': 'admin@platform.ai',
            'password': 'AdminMasterKey123!',
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('admin_dashboard'))

    def test_seed_command_provisions_platform_access_with_django_superuser(self):
        call_command('seed_data', verbosity=0)

        admin = User.objects.get(email='admin@resumescan.ai')
        self.assertTrue(admin.is_active)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password('AdminPassword123!'))
        self.assertFalse(AdminUser.objects.filter(email='admin@resumescan.ai').exists())
