"""
ResumeScan AI — Communication Subsystem Tests
Tests:
- Rejection email template interpolation
- Strict Guardrail: Selected candidates must NEVER be emailed
- Only Rejected candidates receive rejection emails
- Multi-tenant isolation for rejection endpoints
- Asynchronous Celery task execution
"""
from django.test import TestCase, Client as HttpClient
from django.core import mail
from django.urls import reverse
from apps.core.models import Client, User
from apps.billing.models import Plan
from apps.screening.models import Batch, Candidate
from apps.communication.services.mailer import (
    interpolate_template,
    dispatch_batch_rejection_emails
)
from apps.communication.tasks import dispatch_rejection_emails_task
from apps.platform_admin.models import Setting


class CommunicationEngineTests(TestCase):
    def setUp(self):
        # Create plan and tenant
        self.plan = Plan.objects.create(name="Comm Plan", price_inr=1999, resumes_per_month_limit=200)
        self.client_alpha = Client.objects.create(company_name="Alpha Corp", plan=self.plan)
        self.user_alpha = User.objects.create_user(
            email="recruiter@alphacorp.com",
            password="SecurePassword123!",
            client=self.client_alpha
        )

        self.client_beta = Client.objects.create(company_name="Beta Industries", plan=self.plan)
        self.user_beta = User.objects.create_user(
            email="recruiter@betaind.com",
            password="SecurePassword123!",
            client=self.client_beta
        )

        self.http_client = HttpClient()
        self.http_client.login(username="recruiter@alphacorp.com", password="SecurePassword123!")

        # Create batch under Alpha
        self.batch_alpha = Batch.objects.create(
            client=self.client_alpha,
            batch_name="Senior Python Engineer",
            job_description="Python, Django, AWS, PostgreSQL",
            total_files=4
        )

        # Candidates across all three statuses
        self.selected_cand = Candidate.objects.create(
            batch=self.batch_alpha,
            client=self.client_alpha,
            candidate_name="Alice Smith",
            email="alice@example.com",
            status="Selected",
            reason="Exceeds all technical qualifications.",
            resume_file_hash="1" * 64
        )

        self.rejected_cand_1 = Candidate.objects.create(
            batch=self.batch_alpha,
            client=self.client_alpha,
            candidate_name="Bob Jones",
            email="bob@example.com",
            status="Rejected",
            reason="Lacks required backend experience.",
            resume_file_hash="2" * 64
        )

        self.rejected_cand_no_email = Candidate.objects.create(
            batch=self.batch_alpha,
            client=self.client_alpha,
            candidate_name="Charlie Brown",
            email="",
            status="Rejected",
            reason="Incomplete resume.",
            resume_file_hash="3" * 64
        )

        self.review_cand = Candidate.objects.create(
            batch=self.batch_alpha,
            client=self.client_alpha,
            candidate_name="Diana Prince",
            email="diana@example.com",
            status="Needs Review",
            reason="Ambiguous experience overlap.",
            resume_file_hash="4" * 64
        )

    def test_interpolate_template(self):
        """Verifies template variables are properly interpolated."""
        template = "Hi {{candidate_name}}, thank you for applying to {{company_name}} for {{job_title}}."
        result = interpolate_template(
            template,
            candidate_name="Alice",
            company_name="Alpha Corp",
            job_title="Software Architect"
        )
        self.assertEqual(result, "Hi Alice, thank you for applying to Alpha Corp for Software Architect.")

    def test_selected_candidates_never_emailed_guardrail(self):
        """
        CRITICAL GUARDRAIL:
        Selected candidates must NEVER be emailed by the rejection engine.
        Needs Review candidates must also be excluded.
        """
        mail.outbox = []
        custom_template = "Dear {{candidate_name}}, regret to inform you..."

        results = dispatch_batch_rejection_emails(
            batch=self.batch_alpha,
            client=self.client_alpha,
            custom_template=custom_template
        )

        # Only 1 candidate (bob@example.com) should receive an email
        self.assertEqual(results['sent_count'], 1)
        self.assertEqual(len(mail.outbox), 1)

        sent_recipients = [m.to[0] for m in mail.outbox]
        self.assertIn("bob@example.com", sent_recipients)
        self.assertNotIn("alice@example.com", sent_recipients)
        self.assertNotIn("diana@example.com", sent_recipients)

        # Verify database flags
        self.selected_cand.refresh_from_db()
        self.review_cand.refresh_from_db()
        self.rejected_cand_1.refresh_from_db()

        self.assertFalse(self.selected_cand.rejection_email_sent)
        self.assertFalse(self.review_cand.rejection_email_sent)
        self.assertTrue(self.rejected_cand_1.rejection_email_sent)

    def test_rejection_dispatch_http_json_endpoint(self):
        """Recruiter sends custom rejection copy via JSON POST."""
        mail.outbox = []
        payload = {
            "template": "Hello {{candidate_name}},\n\nUpdate from {{company_name}} regarding {{job_title}}."
        }

        url = reverse('batch_send_rejections', kwargs={'batch_id': self.batch_alpha.id})
        response = self.http_client.post(
            url,
            data=payload,
            content_type="application/json"
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['sent_count'], 1)
        self.assertEqual(data['failed_count'], 0)
        self.assertEqual(data['pending_count'], 1)  # Charlie Brown had empty email
        self.assertEqual(data['total_rejected'], 2)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Alpha Corp", mail.outbox[0].body)
        self.assertIn("Bob Jones", mail.outbox[0].body)

    def test_rejection_dispatch_tenant_isolation(self):
        """Company Beta cannot dispatch rejection emails for Company Alpha's batch."""
        beta_client = HttpClient()
        beta_client.login(username="recruiter@betaind.com", password="SecurePassword123!")

        url = reverse('batch_send_rejections', kwargs={'batch_id': self.batch_alpha.id})
        response = beta_client.post(
            url,
            data={"template": "Unauthorized attempt"},
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 404)

    def test_celery_task_rejection_dispatch(self):
        """Asynchronous Celery task runs cleanly without errors."""
        mail.outbox = []
        result = dispatch_rejection_emails_task(
            batch_id=str(self.batch_alpha.id),
            client_id=str(self.client_alpha.id),
            custom_template="Task template for {{candidate_name}}"
        )
        self.assertEqual(result['sent_count'], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Task template for Bob Jones", mail.outbox[0].body)
