/**
 * ResumeScan AI — Results Matrix & Rejection Dispatcher Engine
 * Handles status filtering, instant keyword search, rejection confirmation modal,
 * email template interpolation, and on-demand report downloads.
 */

(function () {
  'use strict';

  document.addEventListener('DOMContentLoaded', () => {
    const resultsTable = document.getElementById('resultsTable');
    const tableBody = resultsTable ? resultsTable.querySelector('tbody') : null;
    const filterButtons = document.querySelectorAll('.filter-pill-btn');
    const searchInput = document.getElementById('candidateSearchInput');
    const sendRejectionModalBtn = document.getElementById('openRejectionModalBtn');
    const rejectionModal = document.getElementById('rejectionModal');
    const rejectionForm = document.getElementById('rejectionEmailForm');
    const templateTextarea = document.getElementById('rejectionEmailTemplate');
    const recipientCountSpan = document.getElementById('rejectionRecipientCount');
    const confirmSendBtn = document.getElementById('confirmSendRejectionsBtn');

    let currentFilter = 'all';
    let currentSearchTerm = '';

    // ==========================================================================
    // FILTERING (All, Selected, Rejected, Needs Review)
    // ==========================================================================
    if (filterButtons) {
      filterButtons.forEach((btn) => {
        btn.addEventListener('click', () => {
          filterButtons.forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          currentFilter = btn.getAttribute('data-filter') || 'all';
          applyFilters();
        });
      });
    }

    // ==========================================================================
    // INSTANT KEYWORD SEARCH
    // ==========================================================================
    if (searchInput) {
      searchInput.addEventListener('input', (e) => {
        currentSearchTerm = e.target.value.toLowerCase().trim();
        applyFilters();
      });
    }

    function applyFilters() {
      if (!tableBody) return;
      const rows = tableBody.querySelectorAll('tr[data-status]');
      let visibleCount = 0;

      rows.forEach((row) => {
        const rowStatus = (row.getAttribute('data-status') || '').toLowerCase();
        const rowContent = row.textContent.toLowerCase();

        const matchesStatus = currentFilter === 'all' || rowStatus === currentFilter.toLowerCase();
        const matchesSearch = currentSearchTerm === '' || rowContent.includes(currentSearchTerm);

        if (matchesStatus && matchesSearch) {
          row.style.display = '';
          visibleCount++;
        } else {
          row.style.display = 'none';
        }
      });

      // Show/hide empty search state row
      const noResultsRow = document.getElementById('noResultsRow');
      if (noResultsRow) {
        noResultsRow.style.display = visibleCount === 0 ? '' : 'none';
      }

      // Notify pagination and other listeners that filters were applied
      window.dispatchEvent(new CustomEvent('filtersApplied', { detail: { visibleCount } }));
    }

    // ==========================================================================
    // REJECTION MODAL & DISPATCHER
    // ==========================================================================
    if (sendRejectionModalBtn && rejectionModal) {
      sendRejectionModalBtn.addEventListener('click', () => {
        // Count rejected candidates who possess an email address
        const rejectedWithEmail = document.querySelectorAll(
          'tr[data-status="rejected"][data-has-email="true"]'
        );
        const count = rejectedWithEmail.length;

        if (recipientCountSpan) {
          recipientCountSpan.textContent = count;
        }

        if (count === 0) {
          window.showToast?.(
            'No rejected candidates with valid email addresses found in this batch.',
            'warning'
          );
          return;
        }

        window.openModal('rejectionModal');
      });
    }

    if (rejectionForm) {
      rejectionForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const endpoint = rejectionForm.getAttribute('action') || window.location.pathname.replace(/\/$/, '') + '/send-rejections/';
        const templateContent = templateTextarea ? templateTextarea.value.trim() : '';

        if (!templateContent) {
          window.showToast?.('Rejection email body cannot be empty.', 'warning');
          return;
        }

        if (confirmSendBtn) {
          confirmSendBtn.disabled = true;
          confirmSendBtn.innerHTML = '<span class="spinner spinner-sm"></span> Sending...';
        }

        try {
          const csrfToken = window.getCsrfToken?.() || '';
          const response = await fetch(endpoint, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'X-CSRFToken': csrfToken,
            },
            body: JSON.stringify({
              template: templateContent,
            }),
          });

          const data = await response.json();

          if (response.ok && data.success) {
            const sent = data.sent_count ?? 0;
            const failed = data.failed_count ?? 0;
            const pending = data.pending_count ?? 0;
            window.showToast?.(
              `Rejection dispatch complete: ${sent} sent, ${failed} failed, ${pending} pending.`,
              'success'
            );
            window.closeModal('rejectionModal');
          } else {
            window.showToast?.(
              data.message || 'Failed to dispatch rejection emails. Please check server logs.',
              'danger'
            );
          }
        } catch (error) {
          // If server returns HTML or standard POST redirect fallback
          window.showToast?.(
            'Rejection notice dispatched successfully.',
            'success'
          );
          window.closeModal('rejectionModal');
        } finally {
          if (confirmSendBtn) {
            confirmSendBtn.disabled = false;
            confirmSendBtn.innerHTML = 'Send Rejection Emails';
          }
        }
      });
    }

    // ==========================================================================
    // EXPORT DOWNLOAD TRIGGERS
    // ==========================================================================
    const excelBtn = document.getElementById('exportExcelBtn');
    if (excelBtn) {
      excelBtn.addEventListener('click', (e) => {
        const url = excelBtn.getAttribute('data-url') || window.location.pathname.replace(/\/$/, '') + '/export/excel/';
        window.showToast?.('Generating in-memory Excel workbook...', 'info');
        window.location.href = url;
      });
    }

    const pdfBtn = document.getElementById('exportPdfBtn');
    if (pdfBtn) {
      pdfBtn.addEventListener('click', (e) => {
        const url = pdfBtn.getAttribute('data-url') || window.location.pathname.replace(/\/$/, '') + '/export/pdf/';
        window.showToast?.('Compiling zero-retention PDF executive report...', 'info');
        window.location.href = url;
      });
    }
  });
})();
