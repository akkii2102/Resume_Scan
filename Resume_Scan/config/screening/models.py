"""
ResumeScan AI — Screening Models
Zero-Retention Invariant:
No raw CV binary, PDF stream, or extracted raw text is EVER persisted to this database.
Only metadata, contact info, decision reasons, and cryptographic SHA-256 fingerprints are stored.
"""
import uuid
from django.db import models
from core.models import TenantManager


class Batch(models.Model):
    """
    Represents a screening session (up to 100 resumes evaluated against 1 Job Description).
    Strictly scoped to a tenant.
    """
    STATUS_CHOICES = [
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(
        'core.Client',
        on_delete=models.CASCADE,
        related_name='batches'
    )
    job_description = models.TextField()
    batch_name = models.CharField(max_length=255)
    total_files = models.PositiveIntegerField(default=0)
    selected_count = models.PositiveIntegerField(default=0)
    rejected_count = models.PositiveIntegerField(default=0)
    needs_review_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='processing')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TenantManager()

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Batches'

    def __str__(self):
        return f"{self.batch_name} ({self.total_files} files) — {self.client.company_name}"

    @property
    def total_resumes(self):
        """Compatibility property for total candidate resume count."""
        return self.total_files


class Candidate(models.Model):
    """
    Results record for a screened candidate.
    Zero-Retention Compliant:
    Only entities extracted by AI/ML and SHA-256 fingerprint are retained.
    """
    STATUS_CHOICES = [
        ('Selected', 'Selected'),
        ('Rejected', 'Rejected'),
        ('Needs Review', 'Needs Review'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(
        Batch,
        on_delete=models.CASCADE,
        related_name='candidates'
    )
    client = models.ForeignKey(
        'core.Client',
        on_delete=models.CASCADE,
        related_name='candidates'
    )
    candidate_name = models.CharField(max_length=200, default="Unknown Candidate")
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=50, blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Needs Review')
    reason = models.TextField(blank=True)
    resume_file_hash = models.CharField(max_length=64, help_text="SHA-256 fingerprint of the ephemeral file")
    ml_similarity_score = models.FloatField(null=True, blank=True)
    rejection_email_sent = models.BooleanField(default=False)
    scanned_at = models.DateTimeField(auto_now_add=True)

    objects = TenantManager()

    class Meta:
        ordering = ['-scanned_at']

    def __str__(self):
        return f"{self.candidate_name} — {self.status} ({self.batch.batch_name})"
