/**
 * ResumeScan AI — Main Application JavaScript
 * Global utilities, Theme Switching, Mobile Sidebar, Modals, Toast notifications,
 * and CSRF token handling.
 */

(function () {
  'use strict';

  // ==========================================================================
  // CSRF TOKEN HELPER
  // ==========================================================================
  window.getCsrfToken = function () {
    // Check meta tag first
    const metaTag = document.querySelector('meta[name="csrf-token"]');
    if (metaTag && metaTag.getAttribute('content')) {
      return metaTag.getAttribute('content');
    }
    // Fallback: check hidden input in forms
    const inputTag = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (inputTag && inputTag.value) {
      return inputTag.value;
    }
    // Fallback: read cookie
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
      const cookies = document.cookie.split(';');
      for (let i = 0; i < cookies.length; i++) {
        const cookie = cookies[i].trim();
        if (cookie.substring(0, 10) === 'csrftoken=') {
          cookieValue = decodeURIComponent(cookie.substring(10));
          break;
        }
      }
    }
    return cookieValue || '';
  };

  // ==========================================================================
  // THEME SWITCHER (Light / Dark)
  // ==========================================================================
  function initTheme() {
    const savedTheme = localStorage.getItem('resumescan_theme');
    const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    const theme = savedTheme || (prefersDark ? 'dark' : 'light');

    document.documentElement.setAttribute('data-theme', theme);
    document.body.setAttribute('data-theme', theme);
    updateThemeToggleIcons(theme);

    // Bind theme toggle buttons
    const toggleBtns = document.querySelectorAll('.theme-toggle-btn');
    toggleBtns.forEach((btn) => {
      btn.addEventListener('click', toggleTheme);
    });
  }

  function toggleTheme() {
    const currentTheme = document.documentElement.getAttribute('data-theme') || 'light';
    const newTheme = currentTheme === 'dark' ? 'light' : 'dark';

    document.documentElement.setAttribute('data-theme', newTheme);
    document.body.setAttribute('data-theme', newTheme);
    localStorage.setItem('resumescan_theme', newTheme);
    updateThemeToggleIcons(newTheme);
  }

  function updateThemeToggleIcons(theme) {
    const icons = document.querySelectorAll('.theme-toggle-icon');
    icons.forEach((icon) => {
      if (theme === 'dark') {
        icon.innerHTML = '&#9728;'; // Sun icon
        icon.setAttribute('title', 'Switch to Light Mode');
      } else {
        icon.innerHTML = '&#9790;'; // Moon icon
        icon.setAttribute('title', 'Switch to Dark Mode');
      }
    });
  }

  // ==========================================================================
  // MOBILE SIDEBAR DRAWER
  // ==========================================================================
  function initSidebar() {
    const sidebar = document.querySelector('.app-sidebar');
    const backdrop = document.querySelector('.sidebar-backdrop');
    const toggleBtn = document.querySelector('.sidebar-toggle-btn');

    if (!sidebar) return;

    if (toggleBtn) {
      toggleBtn.addEventListener('click', () => {
        sidebar.classList.toggle('show');
        if (backdrop) backdrop.classList.toggle('show');
      });
    }

    if (backdrop) {
      backdrop.addEventListener('click', () => {
        sidebar.classList.remove('show');
        backdrop.classList.remove('show');
      });
    }

    // Close on ESC key
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && sidebar.classList.contains('show')) {
        sidebar.classList.remove('show');
        if (backdrop) backdrop.classList.remove('show');
      }
    });
  }

  // ==========================================================================
  // MODAL UTILITIES
  // ==========================================================================
  window.openModal = function (modalId) {
    const modal = document.getElementById(modalId);
    if (!modal) return;
    modal.classList.add('active');
    document.body.style.overflow = 'hidden';
  };

  window.closeModal = function (modalId) {
    const modal = document.getElementById(modalId);
    if (!modal) return;
    modal.classList.remove('active');
    document.body.style.overflow = '';
  };

  function initModals() {
    // Backdrop click to close
    document.querySelectorAll('.modal').forEach((modal) => {
      modal.addEventListener('click', (e) => {
        if (e.target.classList.contains('modal-backdrop') || e.target.closest('[data-modal-close]')) {
          const id = modal.id;
          window.closeModal(id);
        }
      });
    });

    // Close on Escape
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        document.querySelectorAll('.modal.active').forEach((modal) => {
          window.closeModal(modal.id);
        });
      }
    });
  }

  // ==========================================================================
  // TOAST NOTIFICATIONS
  // ==========================================================================
  window.showToast = function (message, type = 'info') {
    let container = document.querySelector('.toast-container');
    if (!container) {
      container = document.createElement('div');
      container.className = 'toast-container';
      document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    toast.className = `toast border-${type}`;

    let icon = 'ℹ️';
    if (type === 'success') icon = '✓';
    if (type === 'error' || type === 'danger') icon = '✕';
    if (type === 'warning') icon = '⚠';

    toast.innerHTML = `
      <span style="font-weight: 700; color: var(--color-${type === 'error' ? 'danger' : type})">${icon}</span>
      <span style="flex:1">${message}</span>
      <button style="background:none;border:none;cursor:pointer;color:var(--text-muted);font-size:16px;" onclick="this.parentElement.remove()">×</button>
    `;

    container.appendChild(toast);

    setTimeout(() => {
      toast.style.transition = 'opacity 0.3s ease, transform 0.3s ease';
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(10px)';
      setTimeout(() => toast.remove(), 300);
    }, 4500);
  };

  // ==========================================================================
  // AUTO-DISMISS FLASH MESSAGES
  // ==========================================================================
  function initAlerts() {
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach((alert) => {
      // Manual dismiss button
      const closeBtn = alert.querySelector('.alert-close');
      if (closeBtn) {
        closeBtn.addEventListener('click', () => {
          alert.style.transition = 'opacity 0.25s ease';
          alert.style.opacity = '0';
          setTimeout(() => alert.remove(), 250);
        });
      }

      // Auto dismiss after 4 seconds
      setTimeout(() => {
        if (document.body.contains(alert)) {
          alert.style.transition = 'opacity 0.4s ease';
          alert.style.opacity = '0';
          setTimeout(() => alert.remove(), 400);
        }
      }, 4000);
    });
  }

  // ==========================================================================
  // PASSWORD STRENGTH METER (For Auth)
  // ==========================================================================
  window.calculatePasswordStrength = function (password) {
    let score = 0;
    if (!password) return 0;
    if (password.length >= 8) score += 25;
    if (password.length >= 12) score += 15;
    if (/[A-Z]/.test(password)) score += 20;
    if (/[0-9]/.test(password)) score += 20;
    if (/[^A-Za-z0-9]/.test(password)) score += 20;
    return Math.min(100, score);
  };

  // DOM Content Loaded Handler
  document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    initSidebar();
    initModals();
    initAlerts();
  });
})();
