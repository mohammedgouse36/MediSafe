/**
 * Inventory Table Search, Filter, Sort, and Delete Controller for MediSafe.
 */
(function () {
  "use strict";

  const {
    request,
    escapeHtml,
    renderStatusBadge,
    confirmAction,
    showToast,
    refreshNavbarNotifications,
  } = window.MediSafeAPI;

  document.addEventListener("DOMContentLoaded", () => {
    const tbody = document.getElementById("inventoryTableBody");
    if (!tbody) return;

    const searchInput = document.getElementById("filterSearch");
    const categorySelect = document.getElementById("filterCategory");
    const statusSelect = document.getElementById("filterStatus");
    const stockSelect = document.getElementById("filterStock");
    const sortSelect = document.getElementById("filterSort");
    const countLabel = document.getElementById("inventoryCountLabel");
    const resetBtn = document.getElementById("resetFiltersBtn");

    let debounceTimer = null;

    async function loadInventory() {
      const [sortBy, order] = (sortSelect.value || "expiry_date:asc").split(":");
      const params = new URLSearchParams();
      if (searchInput.value.trim()) params.set("q", searchInput.value.trim());
      if (categorySelect.value) params.set("category", categorySelect.value);
      if (statusSelect.value) params.set("status", statusSelect.value);
      if (stockSelect.value) params.set("stock", stockSelect.value);
      params.set("sort_by", sortBy);
      params.set("order", order);

      try {
        const data = await request(`/api/medicines/?${params.toString()}`);
        countLabel.textContent = `Showing ${data.count} medicine${data.count === 1 ? "" : "s"}`;

        if (!data.medicines.length) {
          tbody.innerHTML = `
            <tr>
              <td colspan="7" class="ms-empty-state">
                <i class="bi bi-inbox"></i>
                <div class="fw-semibold mb-1">No matching medicines found</div>
                <div class="small mb-3">Try adjusting your filters or add a new medicine batch.</div>
                <a href="/medicines/add/" class="btn btn-sm btn-medisafe">Add Medicine</a>
              </td>
            </tr>
          `;
          return;
        }

        tbody.innerHTML = data.medicines
          .map((med) => {
            let stockBadge = "";
            if (med.is_out_of_stock) {
              stockBadge = ' <span class="badge-out-of-stock ms-1">Out</span>';
            } else if (med.is_low_stock) {
              stockBadge = ' <span class="badge-low-stock ms-1">Low</span>';
            }

            return `
              <tr class="${med.is_expired ? "row-expired" : ""}">
                <td>
                  <a href="/medicines/${med.id}/" class="fw-semibold text-decoration-none">${escapeHtml(med.name)}</a>
                </td>
                <td><span class="badge bg-light text-dark border">${escapeHtml(med.category)}</span></td>
                <td class="fw-semibold">${escapeHtml(med.quantity)} ${escapeHtml(med.unit)}${stockBadge}</td>
                <td>${escapeHtml(med.expiry_date)}</td>
                <td>${renderStatusBadge(med.expiry_status, med.status_label)}</td>
                <td class="text-muted small">${escapeHtml(med.batch_number || "—")}</td>
                <td class="text-end text-nowrap">
                  <a href="/medicines/${med.id}/" class="btn btn-sm btn-outline-secondary" title="View Details">
                    <i class="bi bi-eye"></i>
                  </a>
                  <a href="/medicines/${med.id}/edit/" class="btn btn-sm btn-outline-primary" title="Edit">
                    <i class="bi bi-pencil"></i>
                  </a>
                  <button
                    type="button"
                    class="btn btn-sm btn-outline-danger"
                    data-delete-id="${med.id}"
                    data-delete-name="${escapeHtml(med.name)}"
                    title="Delete"
                  >
                    <i class="bi bi-trash"></i>
                  </button>
                </td>
              </tr>
            `;
          })
          .join("");

        tbody.querySelectorAll("[data-delete-id]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const medId = btn.dataset.deleteId;
            const medName = btn.dataset.deleteName;
            const confirmed = await confirmAction({
              title: "Delete Medicine",
              message: `Are you sure you want to delete "${medName}"? This cannot be undone.`,
              confirmText: "Delete",
            });
            if (!confirmed) return;

            try {
              await request(`/api/medicines/${medId}/`, { method: "DELETE" });
              showToast(`Deleted "${medName}".`, "success");
              loadInventory();
              refreshNavbarNotifications();
            } catch (err) {
              showToast(err.message, "danger");
            }
          });
        });
      } catch (err) {
        tbody.innerHTML = `
          <tr>
            <td colspan="7" class="text-center text-danger py-4">${escapeHtml(err.message)}</td>
          </tr>
        `;
      }
    }

    searchInput.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(loadInventory, 250);
    });

    [categorySelect, statusSelect, stockSelect, sortSelect].forEach((el) => {
      el.addEventListener("change", loadInventory);
    });

    resetBtn.addEventListener("click", () => {
      searchInput.value = "";
      categorySelect.value = "";
      statusSelect.value = "";
      stockSelect.value = "";
      sortSelect.value = "expiry_date:asc";
      loadInventory();
    });

    loadInventory();
  });
})();