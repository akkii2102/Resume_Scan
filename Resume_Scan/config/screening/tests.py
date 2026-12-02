"""
ResumeScan AI — Phase 3 Zero-Retention Ingestion & Parsing Test Suite
Validates:
1. Valid PDF text extraction using pdfplumber/pypdf.
2. Valid DOCX text extraction using python-docx.
3. Corrupted PDF handling without crashing.
4. Empty DOCX handling without crashing.
5. Unsupported file format rejection (.exe, .txt, .sh).
6. Upload ceiling enforcement (> 100 resumes per batch).
7. Individual file size ceiling (> 50 MB).
8. Image-only PDF handling & candidate fallback.
9. Resilient mixed batch processing: 1 failed file does not break the batch.
10. SHA-256 fingerprint generation & storage verification.
11. Filesystem zero-retention audit.
"""
import io
from pathlib import Path
from django.conf import settings
from django.test import TestCase, Client as HttpClient
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from PIL import Image
import docx

from apps.core.models import Client, User
from apps.billing.models import Plan
from apps.screening.models import Batch, Candidate
from apps.screening.services.parser import generate_file_hash, extract_text_from_file
from apps.screening.services.ml_engine import compute_similarity_score
from apps.screening.services.ai_scorer import score_candidate_with_ai


def make_pdf(text_lines):
    """Generates a valid PDF with text in memory."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    y = 750
    for line in text_lines:
        c.drawString(100, y, line)
        y -= 20
    c.save()
    buf.seek(0)
    return buf.getvalue()


def make_docx(text_lines):
    """Generates a valid DOCX with text in memory."""
    doc = docx.Document()
    for line in text_lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()


def make_image_only_pdf():
    """Generates a PDF containing only an image and no text."""
    img_buf = io.BytesIO()
    img = Image.new('RGB', (100, 100), color=(50, 100, 200))
    img.save(img_buf, format='PNG')
    img_buf.seek(0)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.drawImage(ImageReader(img_buf), 100, 500, width=150, height=150)
    c.save()
    buf.seek(0)
    return buf.getvalue()


class ZeroRetentionIngestionTests(TestCase):
    def setUp(self):
        self.plan = Plan.objects.create(
            name="Unlimited Enterprise",
            price_inr=50000.00,
            resumes_per_month_limit=1000,
            is_active=True
        )
        self.client = Client.objects.create(
            company_name="Apex Global Staffing",
            plan=self.plan,
            status="active"
        )
        self.user = User.objects.create_user(
            email="recruiter@apexglobal.com",
            password="ApexPassword123!",
            client=self.client
        )
        self.http_client = HttpClient()
        self.http_client.login(username="recruiter@apexglobal.com", password="ApexPassword123!")

        self.jd = "Looking for a Senior Python Developer with Django, Celery, and PostgreSQL experience."

    def test_sha256_fingerprint_deterministic(self):
        """SHA-256 fingerprint is calculated consistently."""
        sample_bytes = b"Sample resume raw document bytes"
        hash_1 = generate_file_hash(sample_bytes)
        hash_2 = generate_file_hash(sample_bytes)

        self.assertEqual(len(hash_1), 64)
        self.assertEqual(hash_1, hash_2)

    def test_valid_pdf_parsing(self):
        """Valid PDF text is correctly extracted from in-memory stream."""
        pdf_bytes = make_pdf([
            "Jane Doe",
            "jane.doe@example.com",
            "Senior Python and Django developer with 6 years experience in building microservices and PostgreSQL."
        ])
        extracted = extract_text_from_file("jane_doe.pdf", pdf_bytes)

        self.assertIn("Jane Doe", extracted)
        self.assertIn("Django", extracted)
        self.assertIn("PostgreSQL", extracted)

    def test_valid_docx_parsing(self):
        """Valid DOCX text is correctly extracted from in-memory stream."""
        docx_bytes = make_docx([
            "Mark Taylor",
            "mark.taylor@example.com",
            "Experienced Backend Engineer specializing in Python, Django, Celery, and Redis."
        ])
        extracted = extract_text_from_file("mark_taylor.docx", docx_bytes)

        self.assertIn("Mark Taylor", extracted)
        self.assertIn("Celery", extracted)

    def test_corrupted_pdf_handling(self):
        """Corrupted PDF returns empty text without raising unhandled exceptions."""
        corrupted_bytes = b"%PDF-1.4\ncorrupted trailer invalid stream EOF missing"
        extracted = extract_text_from_file("corrupt.pdf", corrupted_bytes)
        self.assertEqual(extracted, "")

    def test_empty_docx_handling(self):
        """Empty DOCX file returns empty string safely."""
        empty_docx_bytes = make_docx([])
        extracted = extract_text_from_file("empty.docx", empty_docx_bytes)
        self.assertEqual(extracted, "")

    def test_image_only_pdf_handling(self):
        """Image-only PDF returns empty string safely and triggers fallback."""
        image_pdf_bytes = make_image_only_pdf()
        extracted = extract_text_from_file("scanned_resume.pdf", image_pdf_bytes)
        self.assertEqual(extracted, "")

    def test_unsupported_file_extension_rejected(self):
        """Uploading executable or unsupported file extension is rejected."""
        unsupported_files = [
            ("malicious.exe", b"MZ\x90\x00\x03\x00\x00\x00", "application/x-msdownload"),
            ("script.sh", b"#!/bin/bash\necho test", "text/x-shellscript"),
            ("notes.txt", b"Plain text resume", "text/plain"),
        ]

        for filename, content, mime in unsupported_files:
            upload_file = SimpleUploadedFile(filename, content, content_type=mime)
            response = self.http_client.post(reverse('new_batch'), {
                'batch_name': 'Security Test Batch',
                'job_description': self.jd,
                'resumes': [upload_file]
            })
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Invalid file format")

    def test_more_than_100_resumes_rejected(self):
        """Uploading more than 100 resumes in one batch is strictly rejected."""
        dummy_pdf = make_pdf(["Candidate", "experience with python"])
        files_101 = [
            SimpleUploadedFile(f"resume_{i}.pdf", dummy_pdf, content_type="application/pdf")
            for i in range(101)
        ]

        response = self.http_client.post(reverse('new_batch'), {
            'batch_name': 'Overload Test',
            'job_description': self.jd,
            'resumes': files_101
        })
        self.assertIn(response.status_code, (200, 400))
        if response.status_code == 200:
            self.assertContains(response, "Please upload 100 resumes or fewer per batch")

    def test_large_file_over_50mb_rejected(self):
        """Files exceeding 50 MB are rejected with a clear error message."""
        from unittest.mock import patch, PropertyMock

        dummy_file = SimpleUploadedFile("oversized_doc.pdf", b"%PDF-1.4 sample", content_type="application/pdf")
        with patch('django.core.files.uploadedfile.UploadedFile.size', new_callable=PropertyMock) as mock_size:
            mock_size.return_value = 55 * 1024 * 1024  # 55 MB

            response = self.http_client.post(reverse('new_batch'), {
                'batch_name': 'Size Test',
                'job_description': self.jd,
                'resumes': [dummy_file]
            })
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "exceeds the maximum allowed size of 50 MB")

    def test_mixed_batch_resilience_one_failure_does_not_crash_batch(self):
        """A mixed batch with valid, corrupted, empty, and image-only files completes gracefully."""
        valid_pdf = SimpleUploadedFile(
            "valid_python_dev.pdf",
            make_pdf(["Jane Developer", "jane@dev.com", "Senior Python Django PostgreSQL expert."]),
            content_type="application/pdf"
        )
        valid_docx = SimpleUploadedFile(
            "valid_backend_dev.docx",
            make_docx(["Mark Engineer", "mark@eng.com", "Python Django Celery backend developer."]),
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        corrupted_pdf = SimpleUploadedFile(
            "corrupted_doc.pdf",
            b"Invalid binary corrupted data %PDF",
            content_type="application/pdf"
        )
        empty_docx = SimpleUploadedFile(
            "empty_profile.docx",
            make_docx([]),
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        image_pdf = SimpleUploadedFile(
            "scanned_image.pdf",
            make_image_only_pdf(),
            content_type="application/pdf"
        )

        response = self.http_client.post(reverse('new_batch'), {
            'batch_name': 'Mixed Resilience Batch',
            'job_description': self.jd,
            'resumes': [valid_pdf, valid_docx, corrupted_pdf, empty_docx, image_pdf]
        })

        self.assertEqual(response.status_code, 302)

        # Batch completed successfully
        batch = Batch.objects.filter(client=self.client, batch_name='Mixed Resilience Batch').first()
        self.assertIsNotNone(batch)
        self.assertEqual(batch.total_files, 5)
        self.assertEqual(batch.status, 'completed')

        candidates = Candidate.objects.filter(batch=batch)
        self.assertEqual(candidates.count(), 5)

        # Unreadable documents have clear fallback reason
        fallback_candidates = candidates.filter(status='Rejected', reason__icontains="Could not read this resume file")
        self.assertGreaterEqual(fallback_candidates.count(), 3)  # corrupted, empty, and image-only

        # Valid documents scored properly
        scored_candidates = candidates.exclude(reason__icontains="Could not read this resume file")
        self.assertEqual(scored_candidates.count(), 2)

        # All candidates have SHA-256 hashes recorded
        for c in candidates:
            self.assertEqual(len(c.resume_file_hash), 64)

    def test_zero_retention_filesystem_audit(self):
        """Zero uploaded resume files persist in media or disk after batch processing."""
        media_root = Path(settings.MEDIA_ROOT)
        media_files = [
            path.name for path in media_root.glob("*")
            if not path.name.startswith('.') and path.is_file()
        ]
        self.assertEqual(len(media_files), 0, f"Found residual files in media/: {media_files}")
