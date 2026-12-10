from django.test import TestCase
from django.urls import reverse

from billing.models import Plan
from core.models import Client as Tenant
from core.models import AdminUser, User
from screening.models import Batch


class AuthenticationRedirectTests(TestCase):
    def setUp(self):
        self.platform_owner = User.objects.create_superuser(
            email="platform-owner@example.com",
            password="SecurePassword123!",
            first_name="Platform Owner",
        )

    def test_anonymous_login_page_renders(self):
        response = self.client.get(reverse("login"))

        self.assertEqual(response.status_code, 200)

    def test_authenticated_platform_owner_can_open_recruiter_login_for_account_switch(self):
        self.client.force_login(self.platform_owner)

        response = self.client.get(reverse("login"))

        self.assertEqual(response.status_code, 200)

    def test_superuser_session_switches_to_recruiter_after_reauthentication(self):
        plan = Plan.objects.create(
            name="Account switch plan",
            price_inr=0,
            resumes_per_month_limit=10,
        )
        tenant = Tenant.objects.create(company_name="Account Switch Client", plan=plan)
        recruiter = User.objects.create_user(
            email="switch-recruiter@example.com",
            password="SecurePassword123!",
            client=tenant,
            role="recruiter",
        )
        self.client.force_login(self.platform_owner)
        session = self.client.session
        session["is_platform_admin"] = True
        session.save()

        response = self.client.post(
            reverse("login"),
            {"email": recruiter.email, "password": "SecurePassword123!"},
        )

        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(
            str(self.client.session["_auth_user_id"]),
            str(recruiter.pk),
        )
        self.assertNotIn("is_platform_admin", self.client.session)
        dashboard_response = self.client.get(reverse("dashboard"))
        self.assertEqual(dashboard_response.status_code, 200)
        self.assertFalse(dashboard_response.context["is_platform_admin"])
        admin_response = self.client.get(reverse("admin_dashboard"))
        self.assertRedirects(admin_response, reverse("admin_login"))

    def test_recruiter_session_switches_to_superuser_after_reauthentication(self):
        plan = Plan.objects.create(
            name="Reverse account switch plan",
            price_inr=0,
            resumes_per_month_limit=10,
        )
        tenant = Tenant.objects.create(company_name="Reverse Switch Client", plan=plan)
        recruiter = User.objects.create_user(
            email="reverse-recruiter@example.com",
            password="SecurePassword123!",
            client=tenant,
        )
        self.client.force_login(recruiter)

        response = self.client.post(
            reverse("admin_login"),
            {"email": self.platform_owner.email, "password": "SecurePassword123!"},
        )

        self.assertRedirects(response, reverse("admin_dashboard"))
        self.assertEqual(
            str(self.client.session["_auth_user_id"]),
            str(self.platform_owner.pk),
        )
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 200)
        recruiter_response = self.client.get(reverse("dashboard"))
        self.assertRedirects(recruiter_response, reverse("login"))

    def test_explicit_logout_allows_switching_between_account_roles(self):
        plan = Plan.objects.create(
            name="Logout switch plan",
            price_inr=0,
            resumes_per_month_limit=10,
        )
        tenant = Tenant.objects.create(company_name="Logout Switch Client", plan=plan)
        recruiter = User.objects.create_user(
            email="logout-switch@example.com",
            password="SecurePassword123!",
            client=tenant,
        )
        self.client.force_login(self.platform_owner)

        admin_logout = self.client.get(reverse("admin_logout"))
        self.assertRedirects(admin_logout, reverse("admin_login"))
        self.assertNotIn("_auth_user_id", self.client.session)

        recruiter_login = self.client.post(
            reverse("login"),
            {"email": recruiter.email, "password": "SecurePassword123!"},
        )
        self.assertRedirects(recruiter_login, reverse("dashboard"))
        self.client.get(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

        superuser_login = self.client.post(
            reverse("admin_login"),
            {"email": self.platform_owner.email, "password": "SecurePassword123!"},
        )
        self.assertRedirects(superuser_login, reverse("admin_dashboard"))

    def test_recruiter_credentials_are_rejected_by_platform_login(self):
        plan = Plan.objects.create(
            name="Role rejection plan",
            price_inr=0,
            resumes_per_month_limit=10,
        )
        tenant = Tenant.objects.create(company_name="Role Rejection Client", plan=plan)
        recruiter = User.objects.create_user(
            email="role-rejection@example.com",
            password="SecurePassword123!",
            client=tenant,
        )

        response = self.client.post(
            reverse("admin_login"),
            {"email": recruiter.email, "password": "SecurePassword123!"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "active superuser account is required")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_superuser_credentials_are_rejected_by_recruiter_login(self):
        response = self.client.post(
            reverse("login"),
            {"email": self.platform_owner.email, "password": "SecurePassword123!"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "not authorized for recruiter access")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_legacy_admin_user_model_cannot_authenticate_to_platform_control(self):
        admin = AdminUser(
            email="legacy-admin@example.com",
            name="Legacy Admin",
            is_superadmin=True,
        )
        admin.set_password("LegacyPassword123!")
        admin.save()

        response = self.client.post(
            reverse("admin_login"),
            {"email": admin.email, "password": "LegacyPassword123!"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_unauthenticated_dashboard_access_redirects_to_role_login_pages(self):
        recruiter_response = self.client.get(reverse("dashboard"))
        admin_response = self.client.get(reverse("admin_dashboard"))

        self.assertEqual(recruiter_response.status_code, 302)
        self.assertIn(reverse("login"), recruiter_response.url)
        self.assertRedirects(admin_response, reverse("admin_login"))

    def test_recruiter_role_is_required_even_when_superuser_has_a_tenant(self):
        plan = Plan.objects.create(
            name="Superuser tenant plan",
            price_inr=0,
            resumes_per_month_limit=10,
        )
        tenant = Tenant.objects.create(company_name="Superuser Tenant", plan=plan)
        tenant_superuser = User.objects.create_superuser(
            email="tenant-superuser@example.com",
            password="SecurePassword123!",
            first_name="Tenant Superuser",
            client=tenant,
        )
        self.client.force_login(tenant_superuser)

        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(response, reverse("login"))

    def test_login_page_loads_after_logout(self):
        self.client.force_login(self.platform_owner)

        logout_response = self.client.get(reverse("logout"))

        self.assertRedirects(logout_response, reverse("login"))
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)

    def test_client_view_opens_the_client_facing_home_page(self):
        self.client.force_login(self.platform_owner)

        response = self.client.get(reverse("admin_dashboard"))

        self.assertContains(response, 'href="/"')
        client_view = self.client.get("/")
        self.assertEqual(client_view.status_code, 200)

    def test_login_rejects_external_and_login_page_next_destinations(self):
        plan = Plan.objects.create(
            name="Redirect test plan",
            price_inr=0,
            resumes_per_month_limit=10,
        )
        tenant = Tenant.objects.create(company_name="Example Client", plan=plan)
        recruiter = User.objects.create_user(
            email="recruiter@example.com",
            password="SecurePassword123!",
            client=tenant,
        )

        for next_url in ("https://example.invalid/", reverse("login")):
            with self.subTest(next_url=next_url):
                response = self.client.post(
                    f"{reverse('login')}?next={next_url}",
                    {"email": recruiter.email, "password": "SecurePassword123!"},
                )

                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.url, reverse("dashboard"))

    def test_client_cannot_access_platform_control_or_another_tenant_batch(self):
        plan = Plan.objects.create(
            name="Tenant isolation test plan",
            price_inr=0,
            resumes_per_month_limit=10,
        )
        tenant = Tenant.objects.create(company_name="Client One", plan=plan)
        other_tenant = Tenant.objects.create(company_name="Client Two", plan=plan)
        recruiter = User.objects.create_user(
            email="client-one@example.com",
            password="SecurePassword123!",
            client=tenant,
        )
        other_batch = Batch.objects.create(
            client=other_tenant,
            batch_name="Private batch",
            job_description="Private job description",
            total_files=1,
        )
        self.client.force_login(recruiter)

        admin_response = self.client.get(reverse("admin_dashboard"))
        batch_response = self.client.get(
            reverse("batch_results", kwargs={"batch_id": other_batch.id})
        )

        self.assertEqual(admin_response.status_code, 302)
        self.assertEqual(admin_response.url, reverse("admin_login"))
        self.assertEqual(batch_response.status_code, 404)
