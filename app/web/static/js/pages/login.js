// JANASEVA AI - Citizen Login Page Script
import { apiFetch, setSession } from '../api.js';
import { getLanguage } from '../i18n.js';
import { showToast } from '../ui.js';

document.addEventListener('DOMContentLoaded', async () => {
    const stepPhone = document.getElementById('stepPhone');
    const stepOtp = document.getElementById('stepOtp');
    const phoneInput = document.getElementById('citizenPhoneInput');
    const otpInput = document.getElementById('citizenOtpInput');
    const requestOtpBtn = document.getElementById('requestOtpBtn');
    const verifyOtpBtn = document.getElementById('verifyOtpBtn');
    const backToPhoneBtn = document.getElementById('backToPhoneBtn');
    const phoneError = document.getElementById('phoneError');
    const otpError = document.getElementById('otpError');
    const displayPhone = document.getElementById('displayPhone');
    const demoPersonaPicker = document.getElementById('demoPersonaPicker');

    let currentPhone = '';

    function clearErrors() {
        if (phoneError) phoneError.textContent = '';
        if (otpError) otpError.textContent = '';
    }

    if (requestOtpBtn) {
        requestOtpBtn.addEventListener('click', async (e) => {
            e.preventDefault();
            clearErrors();
            const phoneVal = phoneInput.value.trim().replace(/\s+/g, '');
            if (!/^[6-9]\d{9}$/.test(phoneVal)) {
                if (phoneError) phoneError.textContent = 'Please enter a valid 10-digit Indian mobile number.';
                return;
            }

            requestOtpBtn.disabled = true;
            requestOtpBtn.textContent = 'Sending OTP...';

            try {
                await apiFetch('/api/v1/auth/otp/request', {
                    method: 'POST',
                    body: { phone: phoneVal },
                });
                currentPhone = phoneVal;
                if (displayPhone) displayPhone.textContent = currentPhone;
                stepPhone.style.display = 'none';
                stepOtp.style.display = 'block';
                if (otpInput) otpInput.focus();
                showToast('OTP sent to ' + currentPhone, 'info');
            } catch (err) {
                if (err.status === 404) {
                    phoneError.innerHTML = 'Phone number not registered. <a href="/register">Create an account here</a>.';
                } else if (err.status === 429) {
                    phoneError.textContent = err.message || 'Account temporarily locked due to too many attempts.';
                } else {
                    phoneError.textContent = err.message || 'Failed to send OTP. Please check your number.';
                }
            } finally {
                requestOtpBtn.disabled = false;
                requestOtpBtn.textContent = 'Send OTP';
            }
        });
    }

    if (verifyOtpBtn) {
        verifyOtpBtn.addEventListener('click', async (e) => {
            e.preventDefault();
            clearErrors();
            const otpVal = otpInput.value.trim();
            if (!/^\d{6}$/.test(otpVal)) {
                if (otpError) otpError.textContent = 'Please enter a valid 6-digit OTP code.';
                return;
            }

            verifyOtpBtn.disabled = true;
            verifyOtpBtn.textContent = 'Verifying...';

            try {
                const res = await apiFetch('/api/v1/auth/otp/verify', {
                    method: 'POST',
                    body: { phone: currentPhone, otp: otpVal },
                });

                setSession({
                    role: 'citizen',
                    token: res.token,
                    citizen_id: res.citizen_id,
                    name: res.name,
                    phone: res.phone,
                    lang: getLanguage(),
                    exp: res.expires_at,
                });

                showToast('Welcome, ' + res.name + '!', 'success');
                window.location.href = '/dashboard';
            } catch (err) {
                if (err.status === 401) {
                    otpError.textContent = 'Invalid OTP code. Please try again.';
                } else if (err.status === 429) {
                    otpError.textContent = err.message || 'Too many attempts. Account locked.';
                } else {
                    otpError.textContent = err.message || 'Verification failed. Please try again.';
                }
            } finally {
                verifyOtpBtn.disabled = false;
                verifyOtpBtn.textContent = 'Verify & Sign In';
            }
        });
    }

    if (backToPhoneBtn) {
        backToPhoneBtn.addEventListener('click', (e) => {
            e.preventDefault();
            clearErrors();
            stepOtp.style.display = 'none';
            stepPhone.style.display = 'block';
            if (phoneInput) phoneInput.focus();
        });
    }

    // Load demo personas if the container is present
    if (demoPersonaPicker) {
        try {
            const personas = await apiFetch('/api/v1/demo/personas');
            if (Array.isArray(personas) && personas.length > 0) {
                demoPersonaPicker.innerHTML = '';
                const title = document.createElement('h4');
                title.className = 'demo-picker-title';
                title.textContent = '⚡ One-Click Demo Personas';
                demoPersonaPicker.appendChild(title);

                const list = document.createElement('div');
                list.className = 'demo-persona-list';

                personas.forEach(p => {
                    const card = document.createElement('button');
                    card.type = 'button';
                    card.className = 'demo-persona-btn';

                    const nameEl = document.createElement('strong');
                    nameEl.textContent = p.name || 'Demo Citizen';

                    const roleEl = document.createElement('span');
                    roleEl.className = 'demo-persona-desc';
                    roleEl.textContent = `${p.description || p.category || 'Citizen'} • ${p.phone || ''}`;

                    card.appendChild(nameEl);
                    card.appendChild(roleEl);

                    card.addEventListener('click', async () => {
                        if (phoneInput) {
                            phoneInput.value = p.phone;
                            requestOtpBtn.click();
                            setTimeout(() => {
                                if (otpInput) {
                                    otpInput.value = '123456';
                                    verifyOtpBtn.click();
                                }
                            }, 500);
                        }
                    });

                    list.appendChild(card);
                });

                demoPersonaPicker.appendChild(list);
            }
        } catch {
            // Demo personas not available, ignore
        }
    }
});
