"""
ResumeScan AI — Platform Super Admin Control Portal Tests
Verifies administrative segregation, dynamic Shopify-style configuration,
plan pricing editor, email template editor, feature flags, and client suspension/plan reassignment.
"""
from decimal import Decimal
from django.test import TestCase, Client as HttpClient
from django.urls import reverse
from core.models import Client, User
from billing.models import Plan
from platform_admin.models import Setting


class PlatformAdminControlTests(TestCase):
    def setUp(self):
        self.plan = Plan.objects.create(
            name="Original Plan",
            price_inr=5000.00,
            resumes_per_month_limit=250,
            is_active=True
        )
        self.enterprise_plan = Plan.objects.create(
            name="Enterprise Custom",
            price_inr=15000.00,
            resumes_per_month_limit=5000,
            is_active=True
        )
        self.client_tenant = Client.objects.create(
            company_name="Acme Recruiters",
            plan=self.plan,
            status="active"
        )
        self.recruiter_user = User.objects.create_user(
            email="recruiter@acme.com",
            password="RecruiterPassword123!",
            client=self.client_tenant
        )

        self.superadmin = User.objects.create_superuser(
            email="superadmin@resumescan.ai",
            password="SuperSecretKey123!",
            first_name="Super Admin Controller",
        )

    def test_recruiter_blocked_from_admin_portal(self):
        """Standard recruiter session is denied access to /platform-control/."""
        http_client = HttpClient()
        http_client.login(username="recruiter@acme.com", password="RecruiterPassword123!")

        response = http_client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response.url)

    def test_admin_authentication_and_logout(self):
        """Django superuser authenticates via /platform-control/login/ and logs out cleanly."""
        http_client = HttpClient()

        # Invalid login fails
        res_fail = http_client.post(reverse('admin_login'), {
            'email': self.superadmin.email,
            'password': 'WrongPassword!'
        })
        self.assertEqual(res_fail.status_code, 200)
        self.assertNotIn('_auth_user_id', http_client.session)

        # Valid login succeeds
        res_ok = http_client.post(reverse('admin_login'), {
            'email': self.superadmin.email,
            'password': 'SuperSecretKey123!'
        })
        self.assertEqual(res_ok.status_code, 302)
        self.assertRedirects(res_ok, reverse('admin_dashboard'))
        self.assertEqual(str(http_client.session['_auth_user_id']), str(self.superadmin.pk))

        # Logout terminates session
        res_logout = http_client.get(reverse('admin_logout'))
        self.assertEqual(res_logout.status_code, 302)
        self.assertNotIn('_auth_user_id', http_client.session)

    def test_admin_client_accounts_page_lists_tenants(self):
        """The super admin client table includes all registered tenant accounts."""
        http_client = HttpClient()
        http_client.force_login(self.superadmin)

        response = http_client.get(reverse('admin_clients'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Acme Recruiters')
        self.assertContains(response, 'Active')

    def test_dynamic_plan_creation_and_price_editor(self):
        """Super Admin creates and updates plan price and limits directly via dashboard."""
        http_client = HttpClient()
        http_client.force_login(self.superadmin)

        # Create a new plan
        create_res = http_client.post(reverse('admin_plans_add'), {
            'name': 'Growth Booster',
            'price_inr': '2999.00',
            'resumes_per_month_limit': '500',
            'is_active': 'on'
        })
        self.assertEqual(create_res.status_code, 302)
        new_plan = Plan.objects.get(name='Growth Booster')
        self.assertEqual(new_plan.price_inr, Decimal('2999.00'))
        self.assertEqual(new_plan.resumes_per_month_limit, 500)

        # Update plan price from 5000 to 7500
        response = http_client.post(reverse('admin_plans_edit', kwargs={'plan_id': self.plan.id}), {
            'name': 'Updated Pro Plan',
            'price_inr': '7500.00',
            'resumes_per_month_limit': '350',
            'is_active': 'on'
        })
        self.assertEqual(response.status_code, 302)

        self.plan.refresh_from_db()
        self.assertEqual(self.plan.name, 'Updated Pro Plan')
        self.assertEqual(self.plan.price_inr, Decimal('7500.00'))
        self.assertEqual(self.plan.resumes_per_month_limit, 350)

    def test_safe_plan_deletion_guardrail(self):
        """Cannot delete a plan with active subscribers; can delete an unused plan."""
        http_client = HttpClient()
        http_client.force_login(self.superadmin)

        # self.plan has Acme Recruiters subscribed -> deletion must be blocked
        res_blocked = http_client.post(reverse('admin_plans_delete', kwargs={'plan_id': self.plan.id}))
        self.assertEqual(res_blocked.status_code, 302)
        self.assertTrue(Plan.objects.filter(id=self.plan.id).exists())

        # Unused plan -> deletion succeeds
        unused_plan = Plan.objects.create(name="Unused Plan", price_inr=99, resumes_per_month_limit=10)
        res_del = http_client.post(reverse('admin_plans_delete', kwargs={'plan_id': unused_plan.id}))
        self.assertEqual(res_del.status_code, 302)
        self.assertFalse(Plan.objects.filter(id=unused_plan.id).exists())

    def test_dynamic_email_template_editor_all_templates(self):
        """Super Admin modifies rejection, welcome, and renewal reminder email copy."""
        http_client = HttpClient()
        http_client.force_login(self.superadmin)

        new_rejection = "Hello {{candidate_name}}, custom rejection from {{company_name}}."
        new_welcome = "Welcome to the portal, {{company_name}}!"
        new_renewal = "Reminder: Your subscription renewal is coming up."

        response = http_client.post(reverse('admin_templates'), {
            'rejection_email_template': new_rejection,
            'welcome_email_template': new_welcome,
            'renewal_reminder_template': new_renewal,
        })
        self.assertEqual(response.status_code, 302)

        self.assertEqual(Setting.get_val('rejection_email_template'), new_rejection)
        self.assertEqual(Setting.get_val('welcome_email_template'), new_welcome)
        self.assertEqual(Setting.get_val('renewal_reminder_template'), new_renewal)

    def test_global_feature_flags_toggle(self):
        """Super Admin updates platform feature flags."""
        http_client = HttpClient()
        http_client.force_login(self.superadmin)

        response = http_client.post(reverse('admin_settings'), {
            'enable_auto_rejections': 'on',
            'enable_pdf_reports': 'on',
            'maintenance_mode': 'on',
            'max_batch_size': '75',
        })
        self.assertEqual(response.status_code, 302)

        self.assertTrue(Setting.get_val('enable_auto_rejections', False))
        self.assertTrue(Setting.get_val('enable_pdf_reports', False))
        self.assertTrue(Setting.get_val('maintenance_mode', False))
        self.assertEqual(Setting.get_val('max_batch_size'), 75)

    def test_client_suspension_and_reactivation(self):
        """Super Admin suspends and reactivates a client account."""
        http_client = HttpClient()
        http_client.force_login(self.superadmin)

        # Suspend
        http_client.get(reverse('admin_toggle_client', kwargs={'client_id': self.client_tenant.id}))
        self.client_tenant.refresh_from_db()
        self.assertEqual(self.client_tenant.status, 'suspended')

        can_scan, error_msg = self.client_tenant.can_scan(5)
        self.assertFalse(can_scan)
        self.assertIn("suspended", error_msg.lower())

        # Reactivate
        http_client.get(reverse('admin_toggle_client', kwargs={'client_id': self.client_tenant.id}))
        self.client_tenant.refresh_from_db()
        self.assertEqual(self.client_tenant.status, 'active')

        can_scan_again, _ = self.client_tenant.can_scan(5)
        self.assertTrue(can_scan_again)

    def test_admin_change_client_subscription_plan(self):
        """Super Admin reassigns a company's subscription plan directly."""
        http_client = HttpClient()
        http_client.force_login(self.superadmin)

        response = http_client.post(
            reverse('admin_change_client_plan', kwargs={'client_id': self.client_tenant.id}),
            {'plan_id': str(self.enterprise_plan.id)}
        )
        self.assertEqual(response.status_code, 302)

        self.client_tenant.refresh_from_db()
        self.assertEqual(self.client_tenant.plan, self.enterprise_plan)
        self.assertEqual(self.client_tenant.plan.resumes_per_month_limit, 5000)
