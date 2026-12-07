/**
 * Client-side authentication handlers for Registration, Login, and Logout.
 */
(function () {
  "use strict";

  const { request, clearFormErrors, showFormErrors, showToast } =
    window.MediSafeAPI;

  document.addEventListener("DOMContentLoaded", () => {
    // 1. Registration Form
    const registerForm = document.getElementById("registerForm");
    if (registerForm) {
      registerForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        clearFormErrors(registerForm);

        const submitBtn = registerForm.querySelector('button[type="submit"]');
        const payload = {
          full_name: registerForm.full_name.value.trim(),
          username: registerForm.username.value.trim(),
          email: registerForm.email.value.trim(),
          password: registerForm.password.value,
        };
        const confirmPassword = registerForm.confirm_password.value;

        if (payload.password !== confirmPassword) {
          showFormErrors(registerForm, "Passwords do not match.", {
            confirm_password: "Confirm password must match your password.",
          });
          return;
        }

        submitBtn.disabled = true;
        submitBtn.innerHTML =
          '<span class="spinner-border spinner-border-sm me-2"></span>Creating Account...';

        try {
          await request("/api/auth/register/", {
            method: "POST",
            body: payload,
          });
          showToast("Account created! Redirecting to dashboard...", "success");
          window.location.href = "/dashboard/";
        } catch (err) {
          showFormErrors(registerForm, err.message, err.details);
          submitBtn.disabled = false;
          submitBtn.innerHTML =
            '<i class="bi bi-person-plus me-1"></i> Create Account';
        }
      });
    }

    // 2. Login Form
    const loginForm = document.getElementById("loginForm");
    if (loginForm) {
      loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        clearFormErrors(loginForm);

        const submitBtn = loginForm.querySelector('button[type="submit"]');
        const nextUrl = loginForm.dataset.nextUrl || "/dashboard/";
        const payload = {
          email: loginForm.email.value.trim(),
          password: loginForm.password.value,
        };

        submitBtn.disabled = true;
        submitBtn.innerHTML =
          '<span class="spinner-border spinner-border-sm me-2"></span>Signing In...';

        try {
          await request("/api/auth/login/", {
            method: "POST",
            body: payload,
          });
          window.location.href = nextUrl;
        } catch (err) {
          showFormErrors(loginForm, err.message, err.details);
          submitBtn.disabled = false;
          submitBtn.innerHTML =
            '<i class="bi bi-box-arrow-in-right me-1"></i> Sign In';
        }
      });
    }

    // 3. Logout Button (in Navbar or Profile Page)
    document.querySelectorAll("[data-logout-btn]").forEach((btn) => {
      btn.addEventListener("click", async (event) => {
        event.preventDefault();
        try {
          await request("/api/auth/logout/", { method: "POST" });
          window.location.href = "/login/";
        } catch (err) {
          showToast(err.message || "Logout failed.", "danger");
        }
      });
    });
  });
})();