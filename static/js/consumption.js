/**
 * Medicine Consumption Recording (with UUID Request Token Idempotency)
 * and Consumption History Loader for MediSafe.
 */
(function () {
  "use strict";

  const {
    request,
    escapeHtml,
    formatDateTime,
    clearFormErrors,
    showFormErrors,
    showToast,
    refreshNavbarNotifications,
  } = window.MediSafeAPI;

  function generateRequestToken() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    return `tok-${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;
  }

  document.addEventListener("DOMContentLoaded", async () => {
    // ------------------------------------------------------------------------
    // 1. Record Consumption Page (/consumption/track/)
    // ------------------------------------------------------------------------
    const consumptionForm = document.getElementById("consumptionForm");
    if (consumptionForm) {
      const medSelect = document.getElementById("consMedicineSelect");
      const unitSelect = document.getElementById("consUnit");
      const stockHint = document.getElementById("selectedStockHint");
      const lowStockList = document.getElementById("lowStockWatchList");
      const preselectedId = consumptionForm.dataset.preselectedId || "";

      let activeRequestToken = generateRequestToken();
      let medicineMap = {};

      async function loadUsableMedicines() {
        const data = await request("/api/medicines/?sort_by=expiry_date&order=asc");
        const usable = data.medicines.filter((m) => m.is_usable);
        medicineMap = {};

        if (!usable.length) {
          medSelect.innerHTML =
            '<option value="">No usable (in-stock &amp; unexpired) medicines available</option>';
          return;
        }

        medSelect.innerHTML =
          '<option value="">-- Choose a medicine --</option>' +
          usable
            .map((m) => {
              medicineMap[m.id] = m;
              const selected = m.id === preselectedId ? "selected" : "";
              return `<option value="${m.id}" ${selected}>${escapeHtml(m.name)} (${escapeHtml(m.quantity)} ${escapeHtml(m.unit)} left • Exp: ${escapeHtml(m.expiry_date)})</option>`;
            })
            .join("");

        syncSelectedUnit();
      }

      function syncSelectedUnit() {
        const med = medicineMap[medSelect.value];
        if (!med) {
          stockHint.textContent = "Expired or zero-stock medicines are blocked from consumption.";
          return;
        }
        stockHint.textContent = `Available stock: ${med.quantity} ${med.unit} (Expires ${med.expiry_date}).`;
        for (let i = 0; i < unitSelect.options.length; i += 1) {
          if (unitSelect.options[i].value.toLowerCase() === med.unit.toLowerCase()) {
            unitSelect.selectedIndex = i;
            break;
          }
        }
      }

      async function loadLowStockPanel() {
        if (!lowStockList) return;
        try {
          const data = await request("/api/consumption/low-stock/");
          if (!data.medicines.length) {
            lowStockList.innerHTML =
              '<div class="text-muted small"><i class="bi bi-check-circle text-success me-1"></i> All active medicines have sufficient stock.</div>';
            return;
          }
          lowStockList.innerHTML = data.medicines
            .map(
              (m) => `
              <div class="d-flex justify-content-between align-items-center border-bottom py-2">
                <div>
                  <a href="/medicines/${m.id}/" class="fw-semibold small text-decoration-none">${escapeHtml(m.name)}</a>
                  <div class="small text-muted">Expires ${escapeHtml(m.expiry_date)}</div>
                </div>
                <span class="${m.is_out_of_stock ? "badge-out-of-stock" : "badge-low-stock"}">
                  ${escapeHtml(m.quantity)} ${escapeHtml(m.unit)}
                </span>
              </div>
            `
            )
            .join("");
        } catch (err) {
          lowStockList.innerHTML = `<div class="text-danger small">${escapeHtml(err.message)}</div>`;
        }
      }

      medSelect.addEventListener("change", syncSelectedUnit);

      consumptionForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        clearFormErrors(consumptionForm);

        const submitBtn = document.getElementById("submitConsumptionBtn");
        const payload = {
          medicine_id: medSelect.value,
          quantity_consumed: consumptionForm.quantity_consumed.value,
          unit: unitSelect.value,
          notes: consumptionForm.notes.value.trim(),
          request_token: activeRequestToken,
        };

        submitBtn.disabled = true;
        const origHtml = submitBtn.innerHTML;
        submitBtn.innerHTML =
          '<span class="spinner-border spinner-border-sm me-2"></span>Recording...';

        try {
          const res = await request("/api/consumption/", {
            method: "POST",
            body: payload,
          });
          showToast(
            `Recorded ${res.consumption_log.quantity_consumed} ${res.consumption_log.unit} of ${res.consumption_log.medicine_name}. Remaining: ${res.medicine.quantity} ${res.medicine.unit}.`,
            "success"
          );
          // Rotate token for the next distinct consumption entry
          activeRequestToken = generateRequestToken();
          consumptionForm.quantity_consumed.value = "";
          consumptionForm.notes.value = "";
          await loadUsableMedicines();
          await loadLowStockPanel();
          refreshNavbarNotifications();
        } catch (err) {
          showFormErrors(consumptionForm, err.message, err.details);
        } finally {
          submitBtn.disabled = false;
          submitBtn.innerHTML = origHtml;
        }
      });

      await Promise.all([loadUsableMedicines(), loadLowStockPanel()]);
    }

    // ------------------------------------------------------------------------
    // 2. Consumption History Page (/consumption/history/)
    // ------------------------------------------------------------------------
    const historyBody = document.getElementById("consumptionHistoryBody");
    if (historyBody) {
      const medFilter = document.getElementById("historyMedicineFilter");
      const countLabel = document.getElementById("historyCountLabel");
      const preselectedMedId = medFilter.dataset.preselectedId || "";

      async function populateMedicineFilter() {
        const data = await request("/api/medicines/?sort_by=name&order=asc");
        medFilter.innerHTML =
          '<option value="">All Medicines</option>' +
          data.medicines
            .map((m) => {
              const sel = m.id === preselectedMedId ? "selected" : "";
              return `<option value="${m.id}" ${sel}>${escapeHtml(m.name)}</option>`;
            })
            .join("");
      }

      async function loadHistory() {
        const query = medFilter.value
          ? `?medicine_id=${encodeURIComponent(medFilter.value)}`
          : "";
        try {
          const data = await request(`/api/consumption/${query}`);
          countLabel.textContent = `${data.count} record${data.count === 1 ? "" : "s"} found`;

          if (!data.logs.length) {
            historyBody.innerHTML = `
              <tr>
                <td colspan="4" class="ms-empty-state">
                  <i class="bi bi-clipboard2-x"></i>
                  <div class="fw-semibold mb-1">No consumption records yet</div>
                  <a href="/consumption/track/" class="btn btn-sm btn-medisafe mt-2">Record Consumption</a>
                </td>
              </tr>
            `;
            return;
          }

          historyBody.innerHTML = data.logs
            .map(
              (log) => `
              <tr>
                <td>${formatDateTime(log.consumed_at)}</td>
                <td>
                  <a href="/medicines/${log.medicine_id}/" class="fw-semibold text-decoration-none">${escapeHtml(log.medicine_name)}</a>
                </td>
                <td><span class="badge bg-primary-subtle text-primary-emphasis fw-semibold">${escapeHtml(log.quantity_consumed)} ${escapeHtml(log.unit)}</span></td>
                <td class="text-muted small">${escapeHtml(log.notes || "—")}</td>
              </tr>
            `
            )
            .join("");
        } catch (err) {
          historyBody.innerHTML = `
            <tr>
              <td colspan="4" class="text-center text-danger py-4">${escapeHtml(err.message)}</td>
            </tr>
          `;
        }
      }

      medFilter.addEventListener("change", loadHistory);
      await populateMedicineFilter();
      await loadHistory();
    }
  });
})();