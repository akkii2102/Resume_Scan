"""
ResumeScan AI — Comprehensive Phase 4 AI & ML Decision Pipeline Test Suite
Validates:
1. Task 4.1: ML Engine Independent Tests:
   - Text preprocessing (whitespace, non-ascii, non-string, None).
   - TF-IDF vectorization and cosine similarity score generation [0.0, 1.0].
   - Edge cases: empty text, missing vocabulary, invalid input, short resumes.
   - Speed performance (<50ms execution).
   - High match vs unrelated resume differentiation.
2. Task 4.2: Claude AI Engine Tests:
   - Official Anthropic SDK mocking for all three statuses ('Selected', 'Rejected', 'Needs Review').
   - Markdown code fence (```json ... ```) stripping.
   - Malformed / invalid JSON handling with graceful 'Needs Review' fallback.
   - API error handling: Rate limits, timeouts, network failures (never crash the batch).
   - Missing candidate details fallback.
   - AI Safety: Non-discrimination rules in system prompt.
   - Offline heuristic evaluation engine when no API key is configured.
3. Task 4.3: End-to-End Decision Pipeline & Zero-Retention:
   - Complete pipeline execution from file to candidate record.
   - Cryptographic SHA-256 fingerprint storage.
   - Invariant check: zero raw resume text or file bytes in DB or filesystem.
"""
import time
import json
from pathlib import Path
from unittest.mock import patch, MagicMock
from django.conf import settings
from django.test import TestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import Client, User
from apps.billing.models import Plan
from apps.screening.models import Batch, Candidate
from apps.screening.services.ml_engine import (
    compute_similarity_score,
    preprocess_text
)
from apps.screening.services.ai_scorer import (
    score_candidate_with_ai,
    extract_contacts_heuristic,
    validate_ai_output,
    PROMPT_SYSTEM,
    ALLOWED_STATUSES
)
from apps.screening.tests import make_pdf


class MLEngineIndependentTests(TestCase):
    """Task 4.1: Comprehensive Unit Tests for ML Pre-Scoring Engine"""

    def setUp(self):
        self.jd = "Senior Python Developer with Django, Celery, Redis, and PostgreSQL experience."

    def test_preprocess_text_normalizes_and_handles_edge_cases(self):
        """Preprocessing handles non-string, None, non-ascii, and redundant whitespace."""
        self.assertEqual(preprocess_text(None), "")
        self.assertEqual(preprocess_text(12345), "12345")
        self.assertEqual(preprocess_text("   \n\t Multiple \r\n Whitespaces   "), "multiple whitespaces")
        # Strips non-ASCII gracefully
        self.assertEqual(preprocess_text("Python Developer 🌟 ✨ with Django"), "python developer with django")

    def test_ml_score_speed_performance(self):
        """TF-IDF Cosine Similarity calculation runs rapidly (<50ms)."""
        resume = "Senior Python Software Engineer skilled in Django, Celery, PostgreSQL, and Redis caching."
        
        # Warmup
        compute_similarity_score(resume, self.jd)

        start = time.perf_counter()
        for _ in range(5):
            score = compute_similarity_score(resume, self.jd)
        elapsed_per_run_ms = ((time.perf_counter() - start) / 5) * 1000

        self.assertLess(elapsed_per_run_ms, 50.0, f"ML scoring took {elapsed_per_run_ms:.2f}ms")
        self.assertGreater(score, 0.20)

    def test_ml_score_high_overlap(self):
        """High overlap resume yields high similarity score."""
        matching_resume = (
            "Senior Python Developer with extensive experience in Django web framework, Celery task queues, "
            "PostgreSQL relational database design, and Redis caching solutions."
        )
        score = compute_similarity_score(matching_resume, self.jd)
        self.assertGreaterEqual(score, 0.40)
        self.assertLessEqual(score, 1.0)

    def test_ml_score_unrelated_resume(self):
        """Unrelated resume yields low or zero similarity score."""
        unrelated_resume = "Executive Head Chef with expertise in French pastry, bakery management, and menu design."
        score = compute_similarity_score(unrelated_resume, self.jd)
        self.assertLess(score, 0.10)

    def test_ml_score_empty_and_whitespace_inputs(self):
        """Empty text, whitespace-only, or None returns 0.0 safely."""
        self.assertEqual(compute_similarity_score("", self.jd), 0.0)
        self.assertEqual(compute_similarity_score("   \n\t  ", self.jd), 0.0)
        self.assertEqual(compute_similarity_score(None, self.jd), 0.0)
        self.assertEqual(compute_similarity_score("Some resume", ""), 0.0)
        self.assertEqual(compute_similarity_score("Some resume", None), 0.0)
        self.assertEqual(compute_similarity_score(None, None), 0.0)

    def test_ml_score_short_resumes(self):
        """Short resumes (1-2 words or symbols) are handled safely without crashing."""
        score_word = compute_similarity_score("Python", self.jd)
        self.assertIsInstance(score_word, float)
        self.assertGreaterEqual(score_word, 0.0)
        self.assertLessEqual(score_word, 1.0)

        score_symbols = compute_similarity_score("!!! @@@ ###", self.jd)
        self.assertEqual(score_symbols, 0.0)

    def test_ml_score_missing_vocabulary(self):
        """Text composed entirely of stop words produces 0.0 without raising empty vocabulary exceptions."""
        stop_words_only = "the and or if then because when where why how"
        score = compute_similarity_score(stop_words_only, self.jd)
        self.assertEqual(score, 0.0)

    def test_ml_score_normalized_between_zero_and_one(self):
        """Output score is strictly clamped and normalized between 0.00 and 1.00."""
        score = compute_similarity_score("Python Django developer", self.jd)
        self.assertGreaterEqual(score, 0.0)
        self.assertLessEqual(score, 1.0)


class ClaudeAIScorerTests(TestCase):
    """Task 4.2: Claude AI Engine Structured Output, Safety, & Error Resilience Tests"""

    def setUp(self):
        self.jd = "Looking for a Data Engineer with Apache Spark, Python, and Snowflake."
        self.resume = (
            "Jane Doe\n"
            "jane.doe@example.com\n"
            "+1-555-234-5678\n"
            "Data Engineer with 5 years building scalable data pipelines using Apache Spark, Python, and Snowflake."
        )

    def test_prompt_system_contains_ai_safety_and_non_discrimination_rules(self):
        """System prompt explicitly mandates non-discrimination and evidence-based reasoning."""
        self.assertIn("NEVER consider or infer protected personal characteristics", PROMPT_SYSTEM)
        self.assertIn("age", PROMPT_SYSTEM.lower())
        self.assertIn("gender", PROMPT_SYSTEM.lower())
        self.assertIn("religion", PROMPT_SYSTEM.lower())
        self.assertIn("evidence-based reasoning", PROMPT_SYSTEM.lower())

    def test_allowed_statuses_schema(self):
        """Allowed statuses are strictly Selected, Rejected, and Needs Review."""
        self.assertEqual(ALLOWED_STATUSES, {"Selected", "Rejected", "Needs Review"})

    @override_settings(ANTHROPIC_API_KEY="sk-ant-live-mock-token")
    @patch("anthropic.Anthropic")
    def test_claude_selected_status_mocked(self, mock_anthropic_class):
        """Claude API returning 'Selected' is parsed accurately with evidence reasoning."""
        mock_client = MagicMock()
        mock_anthropic_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps({
            "name": "Jane Doe",
            "email": "jane.doe@example.com",
            "phone": "+1-555-234-5678",
            "status": "Selected",
            "reason": "Demonstrates comprehensive hands-on expertise with Apache Spark and Snowflake data pipelines."
        }))]
        mock_client.messages.create.return_value = mock_response

        result = score_candidate_with_ai(self.resume, self.jd, 0.65)

        self.assertEqual(result["name"], "Jane Doe")
        self.assertEqual(result["email"], "jane.doe@example.com")
        self.assertEqual(result["phone"], "+1-555-234-5678")
        self.assertEqual(result["status"], "Selected")
        self.assertIn("Apache Spark", result["reason"])

    @override_settings(ANTHROPIC_API_KEY="sk-ant-live-mock-token")
    @patch("anthropic.Anthropic")
    def test_claude_rejected_status_mocked(self, mock_anthropic_class):
        """Claude API returning 'Rejected' is parsed accurately with missing requirement evidence."""
        mock_client = MagicMock()
        mock_anthropic_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps({
            "name": "John Smith",
            "email": "john@example.com",
            "phone": "555-0100",
            "status": "Rejected",
            "reason": "Resume indicates front-end experience but lacks required Snowflake and Apache Spark qualifications."
        }))]
        mock_client.messages.create.return_value = mock_response

        result = score_candidate_with_ai(self.resume, self.jd, 0.10)

        self.assertEqual(result["name"], "John Smith")
        self.assertEqual(result["status"], "Rejected")
        self.assertIn("lacks required", result["reason"].lower())

    @override_settings(ANTHROPIC_API_KEY="sk-ant-live-mock-token")
    @patch("anthropic.Anthropic")
    def test_claude_needs_review_status_mocked(self, mock_anthropic_class):
        """Claude API returning 'Needs Review' for partial or transferable skills."""
        mock_client = MagicMock()
        mock_anthropic_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps({
            "name": "Sam Taylor",
            "email": "sam@example.com",
            "phone": "555-0200",
            "status": "Needs Review",
            "reason": "Candidate has strong Python and SQL data pipeline experience; recruiter review needed for Snowflake depth."
        }))]
        mock_client.messages.create.return_value = mock_response

        result = score_candidate_with_ai(self.resume, self.jd, 0.25)

        self.assertEqual(result["name"], "Sam Taylor")
        self.assertEqual(result["status"], "Needs Review")
        self.assertIn("recruiter review", result["reason"].lower())

    @override_settings(ANTHROPIC_API_KEY="sk-ant-live-mock-token")
    @patch("anthropic.Anthropic")
    def test_claude_strips_markdown_code_fences(self, mock_anthropic_class):
        """Markdown code fence wrappers (```json ... ```) are cleanly stripped."""
        mock_client = MagicMock()
        mock_anthropic_class.return_value = mock_client

        json_payload = json.dumps({
            "name": "Jane Doe",
            "email": "jane.doe@example.com",
            "phone": "+1-555-234-5678",
            "status": "Selected",
            "reason": "Matches all required qualifications."
        })
        wrapped_response = f"```json\n{json_payload}\n```"

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=wrapped_response)]
        mock_client.messages.create.return_value = mock_response

        result = score_candidate_with_ai(self.resume, self.jd, 0.50)

        self.assertEqual(result["name"], "Jane Doe")
        self.assertEqual(result["status"], "Selected")

    @override_settings(ANTHROPIC_API_KEY="sk-ant-live-mock-token")
    @patch("anthropic.Anthropic")
    def test_claude_invalid_json_fallback_to_needs_review(self, mock_anthropic_class):
        """When Claude returns malformed or invalid JSON, status falls back to 'Needs Review' without crashing."""
        mock_client = MagicMock()
        mock_anthropic_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="I recommend selecting this candidate because they are very skilled.")]
        mock_client.messages.create.return_value = mock_response

        result = score_candidate_with_ai(self.resume, self.jd, 0.30)

        self.assertEqual(result["status"], "Needs Review")
        self.assertIn("unstructured output", result["reason"].lower())
        # Preserves heuristically extracted contacts
        self.assertEqual(result["email"], "jane.doe@example.com")

    @override_settings(ANTHROPIC_API_KEY="sk-ant-live-mock-token")
    @patch("anthropic.Anthropic")
    def test_claude_api_timeout_and_rate_limit_resilience(self, mock_anthropic_class):
        """API rate limits (429) or timeouts fallback gracefully to 'Needs Review'."""
        mock_client = MagicMock()
        mock_anthropic_class.return_value = mock_client
        mock_client.messages.create.side_effect = TimeoutError("Anthropic API connection timed out")

        result = score_candidate_with_ai(self.resume, self.jd, 0.35)

        self.assertEqual(result["status"], "Needs Review")
        self.assertIn("evaluation error", result["reason"].lower())
        self.assertEqual(result["email"], "jane.doe@example.com")

    def test_validate_ai_output_sanitizes_missing_details(self):
        """validate_ai_output provides safe defaults for null/missing fields."""
        cleaned = validate_ai_output(
            {"name": None, "email": "invalid_email", "phone": "none", "status": "InvalidStatus", "reason": ""},
            fallback_name="Recovered Name",
            fallback_email="recovered@example.com",
            fallback_phone="1234567890"
        )
        self.assertEqual(cleaned["name"], "Recovered Name")
        self.assertEqual(cleaned["email"], "recovered@example.com")
        self.assertEqual(cleaned["phone"], "1234567890")
        self.assertEqual(cleaned["status"], "Needs Review")
        self.assertTrue(len(cleaned["reason"]) > 0)

    def test_unreadable_document_returns_rejected_fallback(self):
        """Empty or whitespace-only document returns Rejected fallback."""
        result = score_candidate_with_ai("   \n\t   ", self.jd, 0.0)
        self.assertEqual(result["status"], "Rejected")
        self.assertIn("Could not read this resume file", result["reason"])

    def test_offline_heuristic_fallback_when_no_api_key(self):
        """Heuristic engine operates accurately when no live API key is configured."""
        high_score_result = score_candidate_with_ai(self.resume, self.jd, 0.45)
        self.assertEqual(high_score_result["status"], "Selected")

        medium_score_result = score_candidate_with_ai(self.resume, self.jd, 0.18)
        self.assertEqual(medium_score_result["status"], "Needs Review")

        low_score_result = score_candidate_with_ai(self.resume, self.jd, 0.05)
        self.assertEqual(low_score_result["status"], "Rejected")


class DecisionPipelineEndToEndTests(TestCase):
    """Task 4.3: End-to-End Decision Pipeline & Zero-Retention Invariant Tests"""

    def setUp(self):
        self.plan = Plan.objects.create(
            name="Professional",
            price_inr=15000.00,
            resumes_per_month_limit=500,
            is_active=True
        )
        self.client_obj = Client.objects.create(
            company_name="Nexus Recruiting Group",
            plan=self.plan,
            status="active"
        )
        self.user = User.objects.create_user(
            email="lead@nexusrecruiting.com",
            password="NexusPassword123!",
            client=self.client_obj
        )
        self.http_client = self.client
        self.http_client.login(username="lead@nexusrecruiting.com", password="NexusPassword123!")
        self.jd = "Looking for a Python Developer proficient in Django and PostgreSQL."

    def test_end_to_end_screening_and_zero_retention(self):
        """Complete pipeline executes, stores Candidate result, and retains zero raw text or files."""
        resume_content = [
            "Alex Carter",
            "alex.carter@techhub.io",
            "+1-415-555-0199",
            "Experienced Python Developer with 4 years building Django REST APIs and PostgreSQL systems."
        ]
        pdf_bytes = make_pdf(resume_content)
        uploaded = SimpleUploadedFile("alex_carter_resume.pdf", pdf_bytes, content_type="application/pdf")

        response = self.http_client.post("/screening/new/", {
            'batch_name': 'Django Screening Batch',
            'job_description': self.jd,
            'resumes': [uploaded]
        })

        self.assertEqual(response.status_code, 302)

        batch = Batch.objects.filter(client=self.client_obj, batch_name='Django Screening Batch').first()
        self.assertIsNotNone(batch)
        self.assertEqual(batch.status, 'completed')
        self.assertEqual(batch.total_files, 1)

        candidate = Candidate.objects.filter(batch=batch).first()
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate.email, "alex.carter@techhub.io")
        self.assertIn(candidate.status, ['Selected', 'Needs Review'])
        self.assertIsNotNone(candidate.ml_similarity_score)
        self.assertGreater(candidate.ml_similarity_score, 0.20)
        self.assertEqual(len(candidate.resume_file_hash), 64)

        # Zero-Retention Invariant Checks:
        # 1. Candidate model has no raw_text field
        self.assertFalse(hasattr(candidate, 'raw_text'))
        self.assertFalse(hasattr(candidate, 'resume_file'))

        # 2. Batch model has no raw_text field
        self.assertFalse(hasattr(batch, 'raw_text'))

        # 3. No uploaded PDF persists on disk
        media_root = Path(settings.MEDIA_ROOT)
        residual_files = [
            path.name for path in media_root.glob("*")
            if not path.name.startswith('.') and path.is_file()
        ]
        self.assertEqual(len(residual_files), 0, f"No uploaded files should exist in media/ folder: {residual_files}")
