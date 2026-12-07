/**
 * In-App Notifications & Alerts Controller for MediSafe.
 */
(function () {
  "use strict";

  const {
    request,
    escapeHtml,
    formatDateTime,
    showToast,
    updateNavbarBadge,
  } = window.MediSafeAPI;

  document.addEventListener("DOMContentLoaded", () => {
    const container = document.getElementById("notificationsContainer");
    if (!container) return;

    const unreadSwitch = document.getElementById("unreadOnlySwitch");
    const markAllBtn = document.getElementById("markAllReadBtn");

    async function loadNotifications() {
      const unreadOnly = unreadSwitch && unreadSwitch.checked ? "true" : "false";
      try {
        const data = await request(`/api/notifications/?unread_only=${unreadOnly}`);
        updateNavbarBadge(data.unread_count);

        if (!data.notifications.length) {
          container.innerHTML = `
            <div class="ms-card ms-empty-state">
              <i class="bi bi-bell-slash"></i>
              <div class="fw-semibold mb-1">No notifications to display</div>
              <div class="small">Your inventory alerts will appear here automatically.</div>
            </div>
          `;
          return;
        }

        container.innerHTML = data.notifications
          .map((n) => {
            const unreadClass = !n.is_read
              ? `notif-item-unread notif-item-${n.severity}`
              : "opacity-75";
            return `
              <div class="ms-card p-3 p-md-4 ${unreadClass}">
                <div class="d-flex flex-column flex-md-row justify-content-between align-items-md-center gap-2">
                  <div>
                    <div class="d-flex align-items-center gap-2 mb-1">
                      <span class="badge ${n.severity === "danger" ? "bg-danger" : "bg-warning text-dark"}">
                        ${escapeHtml(n.type.replace(/_/g, " ").toUpperCase())}
                      </span>
                      ${!n.is_read ? '<span class="badge bg-primary">New</span>' : '<span class="badge bg-secondary">Read</span>'}
                      <span class="small text-muted">${formatDateTime(n.created_at)}</span>
                    </div>
                    <h6 class="fw-bold mb-1">${escapeHtml(n.title)}</h6>
                    <p class="small mb-0 text-muted">${escapeHtml(n.message)}</p>
                  </div>

                  <div class="d-flex gap-2 text-nowrap">
                    ${
                      n.medicine_id
                        ? `<a href="/medicines/${n.medicine_id}/" class="btn btn-sm btn-outline-secondary">Inspect</a>`
                        : ""
                    }
                    ${
                      !n.is_read
                        ? `<button type="button" class="btn btn-sm btn-outline-primary" data-mark-read="${n.id}">Mark Read</button>`
                        : ""
                    }
                  </div>
                </div>
              </div>
            `;
          })
          .join("");

        container.querySelectorAll("[data-mark-read]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            try {
              const res = await request(`/api/notifications/${btn.dataset.markRead}/read/`, {
                method: "POST",
              });
              updateNavbarBadge(res.unread_count);
              loadNotifications();
            } catch (err) {
              showToast(err.message, "danger");
            }
          });
        });
      } catch (err) {
        container.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
      }
    }

    if (unreadSwitch) {
      unreadSwitch.addEventListener("change", loadNotifications);
    }

    if (markAllBtn) {
      markAllBtn.addEventListener("click", async () => {
        try {
          await request("/api/notifications/read-all/", { method: "POST" });
          updateNavbarBadge(0);
          showToast("All notifications marked as read.", "success");
          loadNotifications();
        } catch (err) {
          showToast(err.message, "danger");
        }
      });
    }

    loadNotifications();
  });
})();