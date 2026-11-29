// JANASEVA AI - Officer Login Page Script
import { apiFetch, setSession } from '../api.js';
import { showToast } from '../ui.js';

document.addEventListener('DOMContentLoaded', () => {
    const loginForm = document.getElementById('officerLoginForm');
    const nameInput = document.getElementById('officerName');
    const passwordInput = document.getElementById('officerPassword');
    const loginBtn = document.getElementById('officerLoginBtn');
    const nameError = document.getElementById('nameError');
    const passwordError = document.getElementById('passwordError');
    const formError = document.getElementById('formError');

    function clearErrors() {
        if (nameError) nameError.textContent = '';
        if (passwordError) passwordError.textContent = '';
        if (formError) formError.textContent = '';
    }

    if (loginForm) {
        loginForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            clearErrors();

            const name = nameInput.value.trim();
            const password = passwordInput.value;

            let hasError = false;
            if (!name) {
                if (nameError) nameError.textContent = 'Please enter your officer name or ID.';
                hasError = true;
            }
            if (!password) {
                if (passwordError) passwordError.textContent = 'Please enter your password.';
                hasError = true;
            }

            if (hasError) return;

            loginBtn.disabled = true;
            loginBtn.textContent = 'Authenticating...';

            try {
                const res = await apiFetch('/api/v1/officer/login', {
                    method: 'POST',
                    body: { name, password },
                });

                setSession({
                    role: 'officer',
                    token: res.token,
                    name: res.officer,
                    exp: res.expires_at,
                });

                showToast(`Welcome, ${res.officer}!`, 'success');
                window.location.href = '/officer';
            } catch (err) {
                if (err.status === 401) {
                    if (formError) formError.textContent = 'Invalid officer name or password.';
                } else if (err.status === 429) {
                    if (formError) formError.textContent = err.message || 'Account temporarily locked due to too many failed attempts.';
                } else if (err.status === 422 && Array.isArray(err.details)) {
                    err.details.forEach(d => {
                        const field = d.loc?.[1] || d.loc?.[d.loc.length - 1];
                        if (field === 'name' && nameError) nameError.textContent = d.msg;
                        else if (field === 'password' && passwordError) passwordError.textContent = d.msg;
                        else if (formError) formError.textContent = d.msg;
                    });
                } else {
                    if (formError) formError.textContent = err.message || 'Login failed. Please try again.';
                }
            } finally {
                loginBtn.disabled = false;
                loginBtn.textContent = 'Sign In to Officer Desk';
            }
        });
    }

    // Fast one-click demo login button if present
    const demoFastBtn = document.getElementById('demoFastOfficerBtn');
    if (demoFastBtn) {
        demoFastBtn.addEventListener('click', () => {
            if (nameInput) nameInput.value = 'Officer K. Raman';
            if (passwordInput) passwordInput.value = 'dev-officer-password';
            if (loginForm) loginForm.requestSubmit();
        });
    }
});
