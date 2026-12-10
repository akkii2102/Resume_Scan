"""
ResumeScan AI — Reporting Services Tests
Verifies in-memory streaming of Excel and PDF reports without persistent storage.
"""
from django.test import TestCase, Client as HttpClient
from django.urls import reverse
from apps.core.models import Client, User
from apps.billing.models import Plan
from apps.screening.models import Batch, Candidate
from apps.reporting.services.excel import generate_batch_excel
from apps.reporting.services.pdf import generate_batch_pdf


class ReportingServicesTests(TestCase):
    def setUp(self):
        self.plan = Plan.objects.create(name="Report Plan", price_inr=1000, resumes_per_month_limit=100)
        self.client = Client.objects.create(company_name="Apex Global", plan=self.plan)
        self.user = User.objects.create_user(
            email="report_user@apex.com",
            password="ReportPassword123!",
            client=self.client
        )
        self.http_client = HttpClient()
        self.http_client.login(username="report_user@apex.com", password="ReportPassword123!")

        self.batch = Batch.objects.create(
            client=self.client,
            batch_name="Q4 Senior Leadership",
            job_description="VP of Engineering",
            total_files=2
        )
        self.candidate1 = Candidate.objects.create(
            batch=self.batch,
            client=self.client,
            candidate_name="Elena Rostova",
            email="elena@example.com",
            status="Selected",
            reason="Exceptional technical track record and system scaling experience.",
            resume_file_hash="e" * 64
        )
        self.candidate2 = Candidate.objects.create(
            batch=self.batch,
            client=self.client,
            candidate_name="John Doe",
            email="john@example.com",
            status="Rejected",
            reason="Missing required distributed systems architecture background.",
            resume_file_hash="j" * 64
        )

    def test_in_memory_excel_export(self):
        """Excel generation produces non-empty bytes in memory with .xlsx signature."""
        buffer = generate_batch_excel(self.batch, [self.candidate1, self.candidate2])
        excel_bytes = buffer.getvalue()

        # Non-empty and starts with ZIP PK header (standard for .xlsx)
        self.assertGreater(len(excel_bytes), 1000)
        self.assertTrue(excel_bytes.startswith(b'PK'))

        # HTTP Endpoint test
        response = self.http_client.get(reverse('download_excel', kwargs={'batch_id': self.batch.id}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

    def test_in_memory_pdf_export(self):
        """PDF generation produces non-empty bytes in memory with %PDF signature."""
        buffer = generate_batch_pdf(self.batch, [self.candidate1, self.candidate2])
        pdf_bytes = buffer.getvalue()

        # Starts with %PDF header
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))
        self.assertGreater(len(pdf_bytes), 1000)

        # HTTP Endpoint test
        response = self.http_client.get(reverse('download_pdf', kwargs={'batch_id': self.batch.id}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')

    def test_tenant_isolation_blocks_cross_company_report_downloads(self):
        """A user from another company receives HTTP 404 when requesting another tenant's report."""
        # Create second tenant
        client_beta = Client.objects.create(company_name="Beta Recruiting", plan=self.plan)
        User.objects.create_user(
            email="beta_recruiter@beta.com",
            password="BetaPassword123!",
            client=client_beta
        )

        beta_http_client = HttpClient()
        beta_http_client.login(username="beta_recruiter@beta.com", password="BetaPassword123!")

        # Attempt to download Apex Global's Excel report as Beta
        excel_res = beta_http_client.get(reverse('download_excel', kwargs={'batch_id': self.batch.id}))
        self.assertEqual(excel_res.status_code, 404)

        # Attempt to download Apex Global's PDF report as Beta
        pdf_res = beta_http_client.get(reverse('download_pdf', kwargs={'batch_id': self.batch.id}))
        self.assertEqual(pdf_res.status_code, 404)

    def test_reports_dashboard_authenticated(self):
        """Authenticated tenant can load /reports/ and receive HTTP 200 with reports matrix."""
        response = self.http_client.get(reverse('reports'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'client/reports.html')
        self.assertIn('batches', response.context)
        self.assertEqual(response.context['total_batches'], 1)
        self.assertEqual(response.context['total_candidates'], 2)
        self.assertEqual(response.context['total_selected'], 1)
        self.assertEqual(response.context['total_rejected'], 1)
        self.assertContains(response, "Q4 Senior Leadership")
        self.assertContains(response, reverse('download_excel', kwargs={'batch_id': self.batch.id}))

    def test_reports_dashboard_unauthenticated_redirects_to_login(self):
        """Unauthenticated requests to /reports/ are redirected to login."""
        anon_client = HttpClient()
        response = anon_client.get(reverse('reports'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_reports_dashboard_tenant_isolation(self):
        """Reports list strictly scopes batches to the authenticated tenant."""
        client_beta = Client.objects.create(company_name="Beta Recruiting", plan=self.plan)
        User.objects.create_user(
            email="beta_recruiter@beta.com",
            password="BetaPassword123!",
            client=client_beta
        )
        beta_batch = Batch.objects.create(
            client=client_beta,
            batch_name="Beta Exclusive Engineering Batch",
            job_description="DevOps Lead",
            total_files=1
        )

        beta_http_client = HttpClient()
        beta_http_client.login(username="beta_recruiter@beta.com", password="BetaPassword123!")

        response = beta_http_client.get(reverse('reports'))
        self.assertEqual(response.status_code, 200)
        # Beta must see its own batch
        self.assertContains(response, "Beta Exclusive Engineering Batch")
        # Beta must NOT see Apex Global's batch
        self.assertNotContains(response, "Q4 Senior Leadership")

    def test_reports_dashboard_empty_state(self):
        """Client with zero batches renders empty state gracefully without errors."""
        empty_client = Client.objects.create(company_name="Zero Batch Co", plan=self.plan)
        User.objects.create_user(
            email="empty_user@zerobatch.com",
            password="EmptyPassword123!",
            client=empty_client
        )
        empty_http = HttpClient()
        empty_http.login(username="empty_user@zerobatch.com", password="EmptyPassword123!")

        response = empty_http.get(reverse('reports'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No reports available yet")
        self.assertEqual(response.context['total_batches'], 0)
