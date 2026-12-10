"""
ResumeScan AI — Multi-Tenant Isolation & Security Tests
Rigorous verification of multi-tenant boundary security between Company Alpha and Company Beta:
1. Alpha cannot view Beta batches.
2. Beta cannot view Alpha candidates.
3. Changing a batch UUID does not expose another tenant's data.
4. Unauthenticated users cannot access dashboards.
5. Suspended companies are restricted.
"""
import uuid
from django.test import TestCase, Client as HttpClient
from django.urls import reverse
from apps.core.models import Client, User
from apps.billing.models import Plan
from apps.screening.models import Batch, Candidate


class MultiTenancySecurityTests(TestCase):
    def setUp(self):
        self.plan = Plan.objects.create(
            name="Pro Tier",
            price_inr=9999.00,
            resumes_per_month_limit=50,
            is_active=True
        )

        # 1. Company Alpha
        self.client_alpha = Client.objects.create(
            company_name="Company Alpha",
            plan=self.plan,
            status="active"
        )
        self.user_alpha = User.objects.create_user(
            email="alice@alpha.com",
            password="AlphaPassword123!",
            client=self.client_alpha
        )

        # 2. Company Beta
        self.client_beta = Client.objects.create(
            company_name="Company Beta",
            plan=self.plan,
            status="active"
        )
        self.user_beta = User.objects.create_user(
            email="bob@beta.com",
            password="BetaPassword123!",
            client=self.client_beta
        )

        # Batch & Candidate for Company Alpha
        self.batch_alpha = Batch.objects.create(
            client=self.client_alpha,
            batch_name="Alpha Engineering Search",
            job_description="Python Architect Needed",
            total_files=1
        )
        self.candidate_alpha = Candidate.objects.create(
            batch=self.batch_alpha,
            client=self.client_alpha,
            candidate_name="Alpha Candidate John",
            email="john@alphacandidates.com",
            status="Selected",
            resume_file_hash="a" * 64
        )

        # Batch & Candidate for Company Beta
        self.batch_beta = Batch.objects.create(
            client=self.client_beta,
            batch_name="Beta Sales Hiring",
            job_description="Enterprise Sales Executive",
            total_files=1
        )
        self.candidate_beta = Candidate.objects.create(
            batch=self.batch_beta,
            client=self.client_beta,
            candidate_name="Beta Candidate Sarah",
            email="sarah@betacandidates.com",
            status="Rejected",
            resume_file_hash="b" * 64
        )

    def test_alpha_cannot_view_beta_batches(self):
        """Company Alpha cannot view Company Beta's batches via ORM or HTTP."""
        # Database query verification
        alpha_batches = Batch.objects.for_tenant(self.client_alpha)
        self.assertIn(self.batch_alpha, alpha_batches)
        self.assertNotIn(self.batch_beta, alpha_batches)

        # HTTP request verification
        http_client = HttpClient()
        http_client.login(username="alice@alpha.com", password="AlphaPassword123!")

        # Alpha recruiter tries to open Beta's batch results
        response = http_client.get(reverse('batch_results', kwargs={'batch_id': self.batch_beta.id}))
        self.assertEqual(response.status_code, 404)

    def test_beta_cannot_view_alpha_candidates(self):
        """Company Beta cannot view Company Alpha's candidates via ORM or HTTP."""
        # Database query verification
        beta_candidates = Candidate.objects.for_tenant(self.client_beta)
        self.assertIn(self.candidate_beta, beta_candidates)
        self.assertNotIn(self.candidate_alpha, beta_candidates)

        # HTTP request verification
        http_client = HttpClient()
        http_client.login(username="bob@beta.com", password="BetaPassword123!")

        # Beta recruiter tries to open Alpha's batch results
        response = http_client.get(reverse('batch_results', kwargs={'batch_id': self.batch_alpha.id}))
        self.assertEqual(response.status_code, 404)

    def test_changing_batch_uuid_does_not_expose_other_tenant_data(self):
        """Tampering with or substituting batch UUID in URL never leaks another tenant's records."""
        http_client = HttpClient()
        http_client.login(username="bob@beta.com", password="BetaPassword123!")

        # 1. Beta accessing Beta's own batch succeeds
        res_own = http_client.get(reverse('batch_results', kwargs={'batch_id': self.batch_beta.id}))
        self.assertEqual(res_own.status_code, 200)
        self.assertContains(res_own, "Beta Sales Hiring")
        self.assertContains(res_own, "Beta Candidate Sarah")

        # 2. Beta substituting Alpha's UUID is blocked with 404
        res_cross = http_client.get(reverse('batch_results', kwargs={'batch_id': self.batch_alpha.id}))
        self.assertEqual(res_cross.status_code, 404)

        # 3. Random arbitrary UUID returns 404
        random_uuid = uuid.uuid4()
        res_random = http_client.get(reverse('batch_results', kwargs={'batch_id': random_uuid}))
        self.assertEqual(res_random.status_code, 404)

    def test_unauthenticated_users_cannot_access_dashboards(self):
        """Unauthenticated requests to protected endpoints redirect to /login/."""
        anon_client = HttpClient()

        endpoints = [
            reverse('dashboard'),
            reverse('batch_history'),
            reverse('new_batch'),
            reverse('batch_results', kwargs={'batch_id': self.batch_alpha.id}),
            reverse('settings'),
        ]

        for url in endpoints:
            response = anon_client.get(url)
            self.assertEqual(response.status_code, 302, f"Endpoint {url} did not redirect unauthenticated user")
            self.assertIn('login', response.url)

    def test_suspended_company_restrictions(self):
        """Recruiters belonging to a suspended company cannot access dashboard or upload."""
        self.client_alpha.status = 'suspended'
        self.client_alpha.save()

        http_client = HttpClient()
        http_client.login(username="alice@alpha.com", password="AlphaPassword123!")

        response = http_client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('billing_pricing'))

    def test_monthly_quota_gatekeeper(self):
        """Client exceeding monthly quota is prevented from initiating scans."""
        self.client_alpha.resumes_scanned_this_month = 45
        self.client_alpha.save()

        # Uploading 10 resumes when 45/50 used should be rejected
        can_scan, error_msg = self.client_alpha.can_scan(10)
        self.assertFalse(can_scan)
        self.assertIn("Upload exceeds your monthly quota", error_msg)

        # Uploading 5 resumes within quota is permitted
        can_scan, _ = self.client_alpha.can_scan(5)
        self.assertTrue(can_scan)
