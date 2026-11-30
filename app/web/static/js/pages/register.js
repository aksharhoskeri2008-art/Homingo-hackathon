// JANASEVA AI - Citizen Registration Page Script
import { apiFetch, setSession } from '../api.js';
import { getLanguage } from '../i18n.js';
import { showToast } from '../ui.js';

document.addEventListener('DOMContentLoaded', () => {
    const registerForm = document.getElementById('registerForm');
    const registerBtn = document.getElementById('registerBtn');
    const nameInput = document.getElementById('regFullName');
    const phoneInput = document.getElementById('regPhone');
    const pincodeInput = document.getElementById('regPincode');
    const langSelect = document.getElementById('regLang');

    const nameError = document.getElementById('nameError');
    const phoneError = document.getElementById('phoneError');
    const pincodeError = document.getElementById('pincodeError');
    const formError = document.getElementById('formError');

    const regStepForm = document.getElementById('regStepForm');
    const regStepOtp = document.getElementById('regStepOtp');
    const regOtpInput = document.getElementById('regOtpInput');
    const verifyRegOtpBtn = document.getElementById('verifyRegOtpBtn');
    const regOtpError = document.getElementById('regOtpError');
    const regDisplayPhone = document.getElementById('regDisplayPhone');

    let registeredPhone = '';

    function clearErrors() {
        if (nameError) nameError.textContent = '';
        if (phoneError) phoneError.textContent = '';
        if (pincodeError) pincodeError.textContent = '';
        if (formError) formError.textContent = '';
        if (regOtpError) regOtpError.textContent = '';
    }

    if (registerForm) {
        registerForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            clearErrors();

            const full_name = nameInput.value.trim();
            const phone = phoneInput.value.trim().replace(/\s+/g, '');
            const pincode = pincodeInput.value.trim();
            const preferred_lang = langSelect ? langSelect.value : getLanguage();

            let hasError = false;
            if (!full_name) {
                if (nameError) nameError.textContent = 'Please enter your full name.';
                hasError = true;
            }
            if (!/^[6-9]\d{9}$/.test(phone)) {
                if (phoneError) phoneError.textContent = 'Please enter a valid 10-digit Indian mobile number.';
                hasError = true;
            }
            if (!/^\d{6}$/.test(pincode)) {
                if (pincodeError) pincodeError.textContent = 'Please enter a valid 6-digit postal pincode.';
                hasError = true;
            }

            if (hasError) return;

            registerBtn.disabled = true;
            registerBtn.textContent = 'Creating Profile...';

            try {
                await apiFetch('/api/v1/citizens', {
                    method: 'POST',
                    body: {
                        full_name,
                        phone,
                        pincode,
                        preferred_lang,
                    },
                });

                registeredPhone = phone;
                showToast('Registration successful! Sending login OTP...', 'success');

                // Request OTP for immediate sign-in
                await apiFetch('/api/v1/auth/otp/request', {
                    method: 'POST',
                    body: { phone: registeredPhone },
                });

                if (regDisplayPhone) regDisplayPhone.textContent = registeredPhone;
                if (regStepForm) regStepForm.style.display = 'none';
                if (regStepOtp) regStepOtp.style.display = 'block';
                if (regOtpInput) regOtpInput.focus();
            } catch (err) {
                if (err.status === 409) {
                    if (phoneError) {
                        phoneError.innerHTML = 'A citizen with this phone number already exists. <a href="/login">Sign in here</a>.';
                    } else if (formError) {
                        formError.textContent = err.message;
                    }
                } else if (err.status === 422 && Array.isArray(err.details)) {
                    err.details.forEach(detail => {
                        const field = detail.loc?.[1] || detail.loc?.[detail.loc.length - 1];
                        if (field === 'full_name' && nameError) {
                            nameError.textContent = detail.msg;
                        } else if (field === 'phone' && phoneError) {
                            phoneError.textContent = detail.msg;
                        } else if (field === 'pincode' && pincodeError) {
                            pincodeError.textContent = detail.msg;
                        } else if (formError) {
                            formError.textContent = detail.msg;
                        }
                    });
                } else if (err.status === 429) {
                    if (formError) formError.textContent = err.message || 'Rate limit exceeded. Please wait.';
                } else {
                    if (formError) formError.textContent = err.message || 'Registration failed. Please try again.';
                }
            } finally {
                registerBtn.disabled = false;
                registerBtn.textContent = 'Create Citizen Profile';
            }
        });
    }

    if (verifyRegOtpBtn) {
        verifyRegOtpBtn.addEventListener('click', async (e) => {
            e.preventDefault();
            if (regOtpError) regOtpError.textContent = '';
            const otpVal = regOtpInput.value.trim();
            if (!/^\d{6}$/.test(otpVal)) {
                if (regOtpError) regOtpError.textContent = 'Please enter a valid 6-digit OTP code.';
                return;
            }

            verifyRegOtpBtn.disabled = true;
            verifyRegOtpBtn.textContent = 'Verifying...';

            try {
                const res = await apiFetch('/api/v1/auth/otp/verify', {
                    method: 'POST',
                    body: { phone: registeredPhone, otp: otpVal },
                });

                setSession({
                    role: 'citizen',
                    token: res.token,
                    citizen_id: res.citizen_id,
                    name: res.name || null,
                    phone: res.phone || null,
                    lang: res.preferred_lang || getLanguage(),
                    exp: res.expires_at,
                });

                const welcomeMsg = res.name ? `Welcome to Janaseva AI, ${res.name}!` : 'Welcome to Janaseva AI!';
                showToast(welcomeMsg, 'success');
                window.location.href = '/dashboard';
            } catch (err) {
                if (err.status === 401) {
                    if (regOtpError) regOtpError.innerHTML = 'Invalid phone number or OTP. New here? <a href="/register">Register</a>';
                } else if (err.status === 429) {
                    if (regOtpError) regOtpError.textContent = err.message || 'Account locked.';
                } else {
                    if (regOtpError) regOtpError.textContent = err.message || 'Verification failed.';
                }
            } finally {
                verifyRegOtpBtn.disabled = false;
                verifyRegOtpBtn.textContent = 'Verify & Complete Sign In';
            }
        });
    }
});
