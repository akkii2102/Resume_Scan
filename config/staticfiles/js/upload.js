/**
 * ResumeScan AI — Drag-and-Drop Batch Upload Engine
 * Handles multi-file selection (.pdf, .docx), quota validation (max 100 files),
 * file list preview, in-memory removal, and form submission.
 */

(function () {
  'use strict';

  const MAX_FILES = 100;
  const ALLOWED_EXTENSIONS = ['.pdf', '.docx'];
  const MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024; // 50 MB per resume

  let selectedFiles = [];

  document.addEventListener('DOMContentLoaded', () => {
    const dropZone = document.getElementById('dropZone');
    const fileInput = document.getElementById('resumeFileInput');
    const fileListContainer = document.getElementById('fileListContainer');
    const fileCountBadge = document.getElementById('fileCountBadge');
    const uploadForm = document.getElementById('batchUploadForm');
    const submitBtn = document.getElementById('startScanBtn');
    const submitBtnText = document.getElementById('startScanBtnText');
    const submitSpinner = document.getElementById('startScanSpinner');

    if (!dropZone || !fileInput) return;

    // Open file browser on drop zone click
    dropZone.addEventListener('click', (e) => {
      // Don't trigger if click was on remove button or file preview
      if (e.target.closest('.file-remove-btn') || e.target.closest('.file-preview-item')) {
        return;
      }
      fileInput.click();
    });

    // Drag-over styling
    ['dragenter', 'dragover'].forEach((eventName) => {
      dropZone.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.add('drag-over');
      });
    });

    ['dragleave', 'dragend'].forEach((eventName) => {
      dropZone.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.remove('drag-over');
      });
    });

    // Drop handler
    dropZone.addEventListener('drop', (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropZone.classList.remove('drag-over');

      if (e.dataTransfer && e.dataTransfer.files) {
        handleFiles(Array.from(e.dataTransfer.files));
      }
    });

    // File input change handler
    fileInput.addEventListener('change', (e) => {
      if (e.target.files) {
        handleFiles(Array.from(e.target.files));
      }
    });

    // File Processing & Validation
    function handleFiles(files) {
      const invalidTypes = [];
      const oversizedFiles = [];

      files.forEach((file) => {
        const ext = '.' + file.name.split('.').pop().toLowerCase();
        if (!ALLOWED_EXTENSIONS.includes(ext)) {
          invalidTypes.push(file.name);
          return;
        }

        if (file.size > MAX_FILE_SIZE_BYTES) {
          oversizedFiles.push(file.name);
          return;
        }

        // Avoid exact duplicate in current selection
        const isDuplicate = selectedFiles.some(
          (f) => f.name === file.name && f.size === file.size
        );
        if (!isDuplicate) {
          if (selectedFiles.length < MAX_FILES) {
            selectedFiles.push(file);
          }
        }
      });

      if (invalidTypes.length > 0) {
        window.showToast?.(
          `Skipped ${invalidTypes.length} invalid file(s). Only .pdf and .docx are supported.`,
          'warning'
        );
      }

      if (oversizedFiles.length > 0) {
        window.showToast?.(
          `Skipped ${oversizedFiles.length} file(s) exceeding 20MB limit.`,
          'danger'
        );
      }

      if (selectedFiles.length >= MAX_FILES && files.length + selectedFiles.length > MAX_FILES) {
        window.showToast?.(
          `Maximum batch size of ${MAX_FILES} resumes reached. Additional files omitted.`,
          'warning'
        );
      }

      updateSyncState();
    }

    // Synchronize DataTransfer with fileInput and update UI
    function updateSyncState() {
      const dt = new DataTransfer();
      selectedFiles.forEach((file) => dt.items.add(file));
      fileInput.files = dt.files;

      renderFileList();
      updateCounter();
    }

    function removeFile(index) {
      selectedFiles.splice(index, 1);
      updateSyncState();
    }

    function formatBytes(bytes) {
      if (bytes === 0) return '0 B';
      const k = 1024;
      const sizes = ['B', 'KB', 'MB', 'GB'];
      const i = Math.floor(Math.log(bytes) / Math.log(k));
      return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
    }

    function renderFileList() {
      if (!fileListContainer) return;

      if (selectedFiles.length === 0) {
        fileListContainer.innerHTML = '';
        return;
      }

      fileListContainer.innerHTML = selectedFiles
        .map((file, idx) => {
          const isPdf = file.name.toLowerCase().endsWith('.pdf');
          const fileBadge = isPdf
            ? '<span class="badge badge-danger">PDF</span>'
            : '<span class="badge badge-primary">DOCX</span>';

          return `
            <div class="file-preview-item" data-index="${idx}">
              <div class="file-info">
                ${fileBadge}
                <span style="font-weight: 500; overflow: hidden; text-overflow: ellipsis;" title="${file.name}">
                  ${file.name}
                </span>
                <span class="text-muted text-xs">(${formatBytes(file.size)})</span>
              </div>
              <button type="button" class="file-remove-btn" data-index="${idx}" title="Remove file">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <line x1="18" y1="6" x2="6" y2="18"></line>
                  <line x1="6" y1="6" x2="18" y2="18"></line>
                </svg>
              </button>
            </div>
          `;
        })
        .join('');

      // Bind remove buttons
      fileListContainer.querySelectorAll('.file-remove-btn').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          const idx = parseInt(btn.getAttribute('data-index'), 10);
          removeFile(idx);
        });
      });
    }

    function updateCounter() {
      if (fileCountBadge) {
        fileCountBadge.textContent = `${selectedFiles.length} / ${MAX_FILES} files selected`;
        if (selectedFiles.length > 0) {
          fileCountBadge.className = 'badge badge-primary font-semibold';
        } else {
          fileCountBadge.className = 'badge badge-neutral text-muted';
        }
      }
    }

    // Form Submission Guard
    if (uploadForm) {
      uploadForm.addEventListener('submit', (e) => {
        const jdField = document.getElementById('jobDescription');
        const batchNameField = document.getElementById('batchName');

        if (!batchNameField || !batchNameField.value.trim()) {
          e.preventDefault();
          window.showToast?.('Please provide a descriptive Batch Name.', 'warning');
          if (batchNameField) batchNameField.focus();
          return;
        }

        if (!selectedFiles || selectedFiles.length === 0) {
          e.preventDefault();
          window.showToast?.('Please upload at least 1 resume in PDF or DOCX format.', 'warning');
          return;
        }

        if (!jdField || !jdField.value.trim() || jdField.value.trim().length < 30) {
          e.preventDefault();
          window.showToast?.('Please provide a detailed Job Description (minimum 30 characters).', 'warning');
          if (jdField) jdField.focus();
          return;
        }

        // Show loading state on button
        if (submitBtn) {
          submitBtn.disabled = true;
          if (submitBtnText) submitBtnText.textContent = 'Uploading & Initializing AI...';
          if (submitSpinner) submitSpinner.style.display = 'inline-block';
        }
      });
    }
  });
})();
