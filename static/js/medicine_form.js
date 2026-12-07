/**
 * Add & Edit Medicine Form Validation and Submission Handler for MediSafe.
 */
(function () {
  "use strict";

  const { request, clearFormErrors, showFormErrors, showToast } =
    window.MediSafeAPI;

  document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("medicineForm");
    if (!form) return;

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearFormErrors(form);

      const mode = form.dataset.mode || "create";
      const medicineId = form.dataset.medicineId || "";
      const submitBtn = form.querySelector('button[type="submit"]');

      const payload = {
        name: form.name.value.trim(),
        category: form.category.value,
        quantity: form.quantity.value,
        unit: form.unit.value,
        daily_dose: form.daily_dose.value,
        purchase_date: form.purchase_date.value,
        expiry_date: form.expiry_date.value,
        batch_number: form.batch_number.value.trim(),
        description: form.description.value.trim(),
      };

      submitBtn.disabled = true;
      const originalHtml = submitBtn.innerHTML;
      submitBtn.innerHTML =
        '<span class="spinner-border spinner-border-sm me-2"></span>Saving...';

      try {
        if (mode === "edit" && medicineId) {
          await request(`/api/medicines/${medicineId}/`, {
            method: "PUT",
            body: payload,
          });
          showToast("Medicine updated successfully.", "success");
          window.location.href = `/medicines/${medicineId}/`;
        } else {
          const res = await request("/api/medicines/", {
            method: "POST",
            body: payload,
          });
          showToast("Medicine added to inventory.", "success");
          window.location.href = `/medicines/${res.medicine.id}/`;
        }
      } catch (err) {
        showFormErrors(form, err.message, err.details);
        submitBtn.disabled = false;
        submitBtn.innerHTML = originalHtml;
      }
    });
  });
})();