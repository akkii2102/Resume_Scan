"""
ResumeScan AI — Screening Views
Handles batch creation, ephemeral document parsing, AI/ML scoring,
results matrix display, and batch history.
Strict Zero-Retention Law: No uploaded resume file or extracted text is persisted.
"""
import os
import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseBadRequest
from django.contrib import messages
from django.db.models import F
from core.decorators import tenant_required
from screening.models import Batch, Candidate
from screening.services.parser import generate_file_hash, extract_text_from_file
from screening.services.ml_engine import compute_similarity_score
from screening.services.ai_scorer import score_candidate_with_ai
from platform_admin.models import Setting

logger = logging.getLogger(__name__)

MAX_FILE_SIZE_BYTES = 52428800  # 50 MB individual file ceiling
ALLOWED_EXTENSIONS = ('.pdf', '.docx')


@login_required
@tenant_required
def new_batch_view(request):
    """
    Renders batch upload interface and processes multipart resumes.
    Zero-retention compliant: streams files in memory, extracts entities,
    and immediately destroys raw bytes.
    """
    tenant = request.tenant

    # Check maintenance mode
    if Setting.get_val('maintenance_mode', False):
        messages.error(request, "The platform is currently in maintenance mode. New scans are temporarily paused.")
        return redirect('dashboard')

    if request.method == 'POST':
        batch_name = request.POST.get('batch_name', '').strip()
        job_description = request.POST.get('job_description', '').strip()
        files = request.FILES.getlist('resumes')

        if not batch_name:
            messages.error(request, "Please provide a Batch Name or Role Title.")
            return render(request, 'client/new_batch.html', {'client': tenant, 'tenant': tenant})

        if not job_description:
            messages.error(request, "Please enter a target Job Description.")
            return render(request, 'client/new_batch.html', {'client': tenant, 'tenant': tenant, 'batch_name': batch_name})

        if not files:
            messages.error(request, "Please select at least one resume document to scan.")
            return render(request, 'client/new_batch.html', {
                'client': tenant,
                'tenant': tenant,
                'batch_name': batch_name,
                'job_description': job_description
            })

        # Hard limit guardrail: Max 100 resumes per batch
        max_batch_size = Setting.get_val('max_batch_size', 100)
        if len(files) > max_batch_size:
            messages.error(request, f"Please upload {max_batch_size} resumes or fewer per batch (received {len(files)}).")
            return render(request, 'client/new_batch.html', {
                'client': tenant,
                'tenant': tenant,
                'batch_name': batch_name,
                'job_description': job_description
            })

        # Extension and File Size validation (Max 50MB per file)
        for f in files:
            lower_name = f.name.lower()
            if not lower_name.endswith(ALLOWED_EXTENSIONS):
                messages.error(request, f"Invalid file format: '{f.name}'. Only PDF and DOCX files are supported.")
                return render(request, 'client/new_batch.html', {
                    'client': tenant,
                    'tenant': tenant,
                    'batch_name': batch_name,
                    'job_description': job_description
                })

            if f.size > MAX_FILE_SIZE_BYTES:
                messages.error(request, f"File '{f.name}' exceeds the maximum allowed size of 50 MB ({f.size / (1024*1024):.1f} MB).")
                return render(request, 'client/new_batch.html', {
                    'client': tenant,
                    'tenant': tenant,
                    'batch_name': batch_name,
                    'job_description': job_description
                })

        # Quota verification
        can_scan, quota_msg = tenant.can_scan(len(files))
        if not can_scan:
            messages.error(request, quota_msg)
            return redirect('billing_pricing')

        # Initialize Batch record (tenant-scoped)
        batch = Batch.objects.create(
            client=tenant,
            batch_name=batch_name,
            job_description=job_description,
            total_files=len(files),
            status='processing'
        )

        selected_count = 0
        rejected_count = 0
        needs_review_count = 0

        # Processing loop with strict zero-retention cleanup
        for uploaded_file in files:
            temp_disk_path = None
            if hasattr(uploaded_file, 'temporary_file_path'):
                try:
                    temp_disk_path = uploaded_file.temporary_file_path()
                except Exception:
                    temp_disk_path = None

            try:
                # 1. Read bytes in transient memory
                file_bytes = uploaded_file.read()

                # 2. Compute cryptographic SHA-256 fingerprint
                file_hash = generate_file_hash(file_bytes)

                # 3. Extract text in-memory
                raw_text = extract_text_from_file(uploaded_file.name, file_bytes)

                # 4. Zero-Retention Purge: destroy raw file bytes from memory immediately
                del file_bytes

                # 5. Fallback rule: Empty / unreadable document
                if not raw_text or not raw_text.strip():
                    rejected_count += 1
                    Candidate.objects.create(
                        batch=batch,
                        client=tenant,
                        candidate_name=uploaded_file.name.rsplit('.', 1)[0] or "Unknown Candidate",
                        status="Rejected",
                        reason="Could not read this resume file (may be a scanned image). Please review manually.",
                        resume_file_hash=file_hash,
                        ml_similarity_score=0.0
                    )
                    continue

                # 6. ML Pre-Scoring Baseline
                ml_score = compute_similarity_score(raw_text, job_description)

                # 7. AI Decision Engine
                evaluation = score_candidate_with_ai(raw_text, job_description, ml_score)

                # 8. Zero-Retention Purge: destroy raw extracted resume text
                del raw_text

                # 9. Record Candidate Entity (Hash stored, zero raw text stored)
                candidate_status = evaluation.get('status', 'Needs Review')
                if candidate_status == 'Selected':
                    selected_count += 1
                elif candidate_status == 'Rejected':
                    rejected_count += 1
                else:
                    needs_review_count += 1

                Candidate.objects.create(
                    batch=batch,
                    client=tenant,
                    candidate_name=evaluation.get('name') or "Unknown Candidate",
                    email=evaluation.get('email'),
                    phone=evaluation.get('phone'),
                    status=candidate_status,
                    reason=evaluation.get('reason', ''),
                    resume_file_hash=file_hash,
                    ml_similarity_score=ml_score
                )

            except Exception as e:
                # Graceful fault-tolerant resilience: never break batch
                logger.error(f"Processing exception for document {uploaded_file.name}: {str(e)}")
                rejected_count += 1
                Candidate.objects.create(
                    batch=batch,
                    client=tenant,
                    candidate_name=uploaded_file.name.rsplit('.', 1)[0] or "Unknown Candidate",
                    status='Rejected',
                    reason="Could not read this resume file (may be a scanned image). Please review manually.",
                    resume_file_hash="0" * 64
                )
            finally:
                # Zero-Retention guarantee: remove any TemporaryUploadedFile written to disk by Django
                if temp_disk_path and os.path.exists(temp_disk_path):
                    try:
                        os.remove(temp_disk_path)
                    except Exception as clean_err:
                        logger.warning(f"Failed to remove temp file {temp_disk_path}: {clean_err}")

        # Update batch summary counts atomically
        batch.selected_count = selected_count
        batch.rejected_count = rejected_count
        batch.needs_review_count = needs_review_count
        batch.status = 'completed'
        batch.save()

        # Update client monthly usage atomically
        tenant.resumes_scanned_this_month = F('resumes_scanned_this_month') + len(files)
        tenant.save()
        tenant.refresh_from_db()

        messages.success(request, f"Scan completed successfully! Evaluated {len(files)} resumes.")
        return redirect('batch_results', batch_id=batch.id)

    return render(request, 'client/new_batch.html')


@login_required
@tenant_required
def batch_results_view(request, batch_id):
    """
    Results Matrix view displaying evaluated candidates with status indicators,
    evidence-based screening reasons, and recruiter action triggers.
    """
    tenant = request.tenant
    batch = get_object_or_404(Batch.objects.for_tenant(tenant), id=batch_id)
    candidates = Candidate.objects.for_tenant(tenant).filter(batch=batch).order_by('status', '-ml_similarity_score')

    default_template = Setting.get_val(
        'rejection_email_template',
        "Dear {{candidate_name}},\n\nThank you for applying to {{company_name}} for the {{job_title}} position. After careful review, we have decided to pursue other candidates whose experience aligns more closely with our current requirements.\n\nWe wish you success in your job search.\n\nBest regards,\nTalent Acquisition Team\n{{company_name}}"
    )

    context = {
        'batch': batch,
        'candidates': candidates,
        'tenant': tenant,
        'client': tenant,
        'rejection_template': default_template,
    }
    return render(request, 'client/results.html', context)


@login_required
@tenant_required
def batch_history_view(request):
    """
    Historical batches view for the authenticated tenant.
    """
    tenant = request.tenant
    batches = Batch.objects.for_tenant(tenant).order_by('-created_at')

    context = {
        'batches': batches,
        'tenant': tenant,
        'client': tenant,
    }
    return render(request, 'client/batch_history.html', context)


@login_required
@tenant_required
def batch_status_api(request, batch_id):
    """
    JSON API for real-time batch processing progress polling.
    """
    tenant = request.tenant
    batch = get_object_or_404(Batch.objects.for_tenant(tenant), id=batch_id)

    return JsonResponse({
        'batch_id': str(batch.id),
        'status': batch.status,
        'total_files': batch.total_files,
        'selected_count': batch.selected_count,
        'rejected_count': batch.rejected_count,
        'needs_review_count': batch.needs_review_count,
    })
