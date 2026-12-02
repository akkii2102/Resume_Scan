from django.contrib import admin
from .models import Batch, Candidate


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ('batch_name', 'client', 'total_files', 'selected_count', 'rejected_count', 'needs_review_count', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('batch_name', 'client__company_name')


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ('candidate_name', 'status', 'client', 'batch', 'email', 'phone', 'ml_similarity_score', 'rejection_email_sent')
    list_filter = ('status', 'rejection_email_sent', 'scanned_at')
    search_fields = ('candidate_name', 'email', 'resume_file_hash')
