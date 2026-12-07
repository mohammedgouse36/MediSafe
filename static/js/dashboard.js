/**
 * Dashboard Analytics & Chart.js Controller for MediSafe.
 */
(function () {
  "use strict";

  const { request, escapeHtml, formatDateTime, renderStatusBadge, updateNavbarBadge } =
    window.MediSafeAPI;

  let expiryChartInstance = null;
  let categoryChartInstance = null;

  function renderExpiryChart(chartData) {
    const canvas = document.getElementById("expiryDistributionChart");
    if (!canvas || !window.Chart) return;

    if (expiryChartInstance) expiryChartInstance.destroy();
    expiryChartInstance = new window.Chart(canvas, {
      type: "doughnut",
      data: {
        labels: chartData.labels,
        datasets: [
          {
            data: chartData.counts,
            backgroundColor: ["#16a34a", "#f59e0b", "#ea580c", "#dc2626"],
            borderWidth: 2,
            borderColor: "#ffffff",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom" },
        },
      },
    });
  }

  function renderCategoryChart(chartData) {
    const canvas = document.getElementById("categoryDistributionChart");
    if (!canvas || !window.Chart) return;

    if (categoryChartInstance) categoryChartInstance.destroy();
    categoryChartInstance = new window.Chart(canvas, {
      type: "bar",
      data: {
        labels: chartData.labels,
        datasets: [
          {
            label: "Medicine Batches",
            data: chartData.counts,
            backgroundColor: "#0d9488",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
          },
        },
        plugins: {
          legend: { display: false },
        },
      },
    });
  }

  document.addEventListener("DOMContentLoaded", async () => {
    const errorBox = document.getElementById("dashboardError");
    try {
      const data = await request("/api/dashboard/summary/");
      const dash = data.dashboard;
      const kpis = dash.kpis;

      document.getElementById("kpi-total-medicines").textContent = kpis.total_medicines;
      document.getElementById("kpi-active-medicines").textContent = kpis.active_medicines;
      document.getElementById("kpi-expired-medicines").textContent = kpis.expired_medicines;
      document.getElementById("kpi-critical-medicines").textContent = kpis.critical_medicines;
      document.getElementById("kpi-soon-medicines").textContent = kpis.expiring_soon_medicines;
      document.getElementById("kpi-available-inventory").textContent = kpis.total_available_inventory;

      updateNavbarBadge(kpis.unread_notifications_count);

      renderExpiryChart(dash.charts.expiry_distribution);
      renderCategoryChart(dash.charts.category_distribution);

      // Priority Alerts
      const alertsEl = document.getElementById("dashboard-alerts-list");
      if (!dash.unread_notifications.length) {
        alertsEl.innerHTML =
          '<div class="text-muted small py-3 text-center"><i class="bi bi-check-circle text-success me-1"></i> No unread inventory alerts.</div>';
      } else {
        alertsEl.innerHTML = dash.unread_notifications
          .map(
            (n) => `
            <div class="border-bottom py-2">
              <div class="fw-semibold small ${n.severity === "danger" ? "text-danger" : "text-warning-emphasis"}">
                ${escapeHtml(n.title)}
              </div>
              <div class="small text-muted">${escapeHtml(n.message)}</div>
            </div>
          `
          )
          .join("");
      }

      // Recent Additions
      const additionsEl = document.getElementById("dashboard-recent-additions");
      if (!dash.recent_additions.length) {
        additionsEl.innerHTML =
          '<div class="text-muted small py-3 text-center">No medicines added yet. <a href="/medicines/add/">Add your first medicine</a>.</div>';
      } else {
        additionsEl.innerHTML = dash.recent_additions
          .map(
            (m) => `
            <div class="d-flex justify-content-between align-items-center border-bottom py-2">
              <div>
                <a href="/medicines/${m.id}/" class="fw-semibold small text-decoration-none">${escapeHtml(m.name)}</a>
                <div class="small text-muted">${escapeHtml(m.quantity)} ${escapeHtml(m.unit)}</div>
              </div>
              ${renderStatusBadge(m.expiry_status, m.status_label)}
            </div>
          `
          )
          .join("");
      }

      // Recent Consumption
      const consEl = document.getElementById("dashboard-recent-consumption");
      if (!dash.recent_consumption.length) {
        consEl.innerHTML =
          '<div class="text-muted small py-3 text-center">No consumption recorded yet.</div>';
      } else {
        consEl.innerHTML = dash.recent_consumption
          .map(
            (c) => `
            <div class="d-flex justify-content-between align-items-center border-bottom py-2">
              <div>
                <div class="fw-semibold small">${escapeHtml(c.medicine_name)}</div>
                <div class="small text-muted">${formatDateTime(c.consumed_at)}</div>
              </div>
              <span class="badge bg-secondary-subtle text-dark">-${escapeHtml(c.quantity_consumed)} ${escapeHtml(c.unit)}</span>
            </div>
          `
          )
          .join("");
      }
    } catch (err) {
      if (errorBox) {
        errorBox.textContent = err.message;
        errorBox.classList.remove("d-none");
      }
    }
  });
})();