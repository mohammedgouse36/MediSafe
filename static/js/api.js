/**
 * Central HTTP Client, CSRF Manager, Form Validation Renderer,
 * Toast Alerter, and Confirmation Dialog Helper for MediSafe.
 */
(function () {
  "use strict";

  function getCookie(name) {
    const cookies = document.cookie ? document.cookie.split(";") : [];
    for (let i = 0; i < cookies.length; i += 1) {
      const cookie = cookies[i].trim();
      if (cookie.startsWith(name + "=")) {
        return decodeURIComponent(cookie.substring(name.length + 1));
      }
    }
    return "";
  }

  async function ensureCsrfToken() {
    let token = getCookie("csrftoken");
    if (!token) {
      const resp = await fetch("/api/auth/csrf/", {
        method: "GET",
        credentials: "same-origin",
      });
      if (resp.ok) {
        const data = await resp.json();
        token = data.csrfToken || getCookie("csrftoken");
      }
    }
    return token;
  }

  async function request(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = {
      Accept: "application/json",
      ...(options.headers || {}),
    };

    if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
      headers["Content-Type"] = "application/json";
      headers["X-CSRFToken"] = await ensureCsrfToken();
    }

    const fetchConfig = {
      method,
      headers,
      credentials: "same-origin",
    };

    if (options.body !== undefined) {
      fetchConfig.body =
        typeof options.body === "string"
          ? options.body
          : JSON.stringify(options.body);
    }

    let response;
    try {
      response = await fetch(url, fetchConfig);
    } catch (networkErr) {
      const err = new Error("Network error: unable to reach MediSafe server.");
      err.status = 0;
      err.details = {};
      throw err;
    }

    let data = {};
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      data = await response.json();
    }

    if (!response.ok || data.success === false) {
      const err = new Error(
        data.error || `Request failed with status ${response.status}.`
      );
      err.status = response.status;
      err.details = data.details || {};
      throw err;
    }

    return data;
  }

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatDateTime(isoString) {
    if (!isoString) return "—";
    const parsed = new Date(isoString);
    if (Number.isNaN(parsed.getTime())) return escapeHtml(isoString);
    return parsed.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function renderStatusBadge(status, label) {
    const slug = String(status || "safe")
      .toLowerCase()
      .replace(/\s+/g, "_");
    const icons = {
      safe: "bi-check-circle-fill",
      expiring_soon: "bi-clock-history",
      critical: "bi-exclamation-triangle-fill",
      expired: "bi-x-octagon-fill",
    };
    const icon = icons[slug] || "bi-info-circle-fill";
    return `<span class="badge-status badge-status-${escapeHtml(slug)}">
      <i class="bi ${icon}"></i> ${escapeHtml(label || status)}
    </span>`;
  }

  function showToast(message, variant = "success") {
    const container = document.getElementById("ms-toast-container");
    if (!container) return;

    const bgMap = {
      success: "text-bg-success",
      danger: "text-bg-danger",
      warning: "text-bg-warning",
      info: "text-bg-dark",
    };
    const bgClass = bgMap[variant] || "text-bg-dark";

    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center ${bgClass} border-0`;
    toastEl.setAttribute("role", "alert");
    toastEl.setAttribute("aria-live", "assertive");
    toastEl.setAttribute("aria-atomic", "true");
    toastEl.innerHTML = `
      <div class="d-flex">
        <div class="toast-body">${escapeHtml(message)}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
      </div>
    `;
    container.appendChild(toastEl);

    if (window.bootstrap && window.bootstrap.Toast) {
      const toastInstance = new window.bootstrap.Toast(toastEl, { delay: 4000 });
      toastInstance.show();
      toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
    } else {
      setTimeout(() => toastEl.remove(), 4000);
    }
  }

  function clearFormErrors(formEl) {
    if (!formEl) return;
    formEl.querySelectorAll(".is-invalid").forEach((el) => {
      el.classList.remove("is-invalid");
    });
    formEl.querySelectorAll(".invalid-feedback").forEach((el) => {
      el.textContent = "";
    });
    const alertBox = formEl.querySelector("[data-form-alert]");
    if (alertBox) {
      alertBox.classList.add("d-none");
      alertBox.textContent = "";
    }
  }

  function showFormErrors(formEl, message, details = {}) {
    if (!formEl) return;
    clearFormErrors(formEl);

    const alertBox = formEl.querySelector("[data-form-alert]");
    if (alertBox && message) {
      alertBox.textContent = message;
      alertBox.classList.remove("d-none");
    }

    Object.entries(details || {}).forEach(([fieldName, errorText]) => {
      const input = formEl.querySelector(`[name="${fieldName}"]`);
      if (input) {
        input.classList.add("is-invalid");
        const feedback =
          input.parentElement.querySelector(".invalid-feedback") ||
          formEl.querySelector(`[data-error-for="${fieldName}"]`);
        if (feedback) {
          feedback.textContent = errorText;
        }
      }
    });
  }

  function confirmAction({
    title = "Confirm Action",
    message = "Are you sure you want to proceed?",
    confirmText = "Confirm",
    confirmClass = "btn-danger",
  } = {}) {
    return new Promise((resolve) => {
      const modalEl = document.getElementById("msConfirmModal");
      if (!modalEl || !window.bootstrap) {
        resolve(window.confirm(message));
        return;
      }

      const titleEl = modalEl.querySelector("#msConfirmModalTitle");
      const bodyEl = modalEl.querySelector("#msConfirmModalBody");
      const okBtn = modalEl.querySelector("#msConfirmModalOkBtn");

      titleEl.textContent = title;
      bodyEl.textContent = message;
      okBtn.textContent = confirmText;
      okBtn.className = `btn ${confirmClass}`;

      const modal = window.bootstrap.Modal.getOrCreateInstance(modalEl);
      let settled = false;

      const onConfirm = () => {
        settled = true;
        cleanup();
        modal.hide();
        resolve(true);
      };

      const onHidden = () => {
        if (!settled) {
          cleanup();
          resolve(false);
        }
      };

      const cleanup = () => {
        okBtn.removeEventListener("click", onConfirm);
        modalEl.removeEventListener("hidden.bs.modal", onHidden);
      };

      okBtn.addEventListener("click", onConfirm);
      modalEl.addEventListener("hidden.bs.modal", onHidden);
      modal.show();
    });
  }

  function updateNavbarBadge(unreadCount) {
    const badge = document.getElementById("nav-notif-badge");
    if (!badge) return;
    const count = Number(unreadCount) || 0;
    if (count > 0) {
      badge.textContent = count > 99 ? "99+" : String(count);
      badge.classList.remove("d-none");
    } else {
      badge.textContent = "0";
      badge.classList.add("d-none");
    }
  }

  async function refreshNavbarNotifications() {
    const badge = document.getElementById("nav-notif-badge");
    if (!badge) return;
    try {
      const data = await request("/api/notifications/?unread_only=true");
      updateNavbarBadge(data.unread_count);
    } catch (_) {
      // Silently ignore badge refresh failures on transient network hiccups
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    refreshNavbarNotifications();
  });

  window.MediSafeAPI = {
    request,
    escapeHtml,
    formatDateTime,
    renderStatusBadge,
    showToast,
    clearFormErrors,
    showFormErrors,
    confirmAction,
    updateNavbarBadge,
    refreshNavbarNotifications,
  };
})();