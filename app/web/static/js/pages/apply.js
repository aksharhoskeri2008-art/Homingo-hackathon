// JANASEVA AI - Citizen Scheme Application Submission
import { apiFetch, getSession, idempotencyKey } from '../api.js';
import { getLanguage, t } from '../i18n.js';
import { renderErrorPanel, showLoading, hideLoading, showToast, showConfirm } from '../ui.js';

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'citizen') {
        const nextUrl = encodeURIComponent(window.location.pathname);
        window.location.href = `/login?next=${nextUrl}`;
        return;
    }

    const pathParts = window.location.pathname.split('/');
    const code = decodeURIComponent(pathParts[pathParts.length - 1]);
    const formContainer = document.getElementById('applyFormContainer');

    if (!code || !formContainer) return;

    let scheme = null;
    let schemeMeta = {};
    let citizenVault = null;

    try {
        const metaRes = await fetch('/assets/data/scheme_meta.json');
        if (metaRes.ok) schemeMeta = await metaRes.json();
    } catch {
        schemeMeta = {};
    }

    function getMeta(schemeCode) {
        const lang = getLanguage();
        const entry = schemeMeta[schemeCode];
        if (!entry) return null;
        return {
            title: entry.title?.[lang] || entry.title?.en,
            description: entry.short_description?.[lang] || entry.short_description?.en,
            benefits: entry.benefits?.[lang] || entry.benefits?.en,
            category: entry.category?.[lang] || entry.category?.en,
        };
    }

    async function loadApplicationView() {
        showLoading(formContainer, 'Loading scheme application data and vault records...');
        try {
            const [schemes, vault] = await Promise.all([
                apiFetch('/api/v1/schemes'),
                apiFetch(`/api/v1/citizens/${session.citizen_id}/vault`),
            ]);

            scheme = (schemes || []).find(s => s.code === code);
            citizenVault = vault;

            if (!scheme) {
                formContainer.innerHTML = '';
                const errBox = document.createElement('div');
                errBox.className = 'alert alert-danger';
                errBox.textContent = `Scheme '${code}' could not be found.`;
                formContainer.appendChild(errBox);
                return;
            }

            hideLoading(formContainer);
            renderReviewAndApplyForm();
        } catch (err) {
            renderErrorPanel(formContainer, err, loadApplicationView);
        }
    }

    function renderReviewAndApplyForm() {
        formContainer.innerHTML = '';
        const meta = getMeta(scheme.code);

        // Header
        const header = document.createElement('div');
        header.className = 'apply-header card-box mb-4';

        const badge = document.createElement('span');
        badge.className = 'cat-badge mb-2 d-inline-block';
        badge.textContent = (meta?.category || scheme.domain || 'Welfare').toUpperCase();

        const title = document.createElement('h2');
        title.className = 'mb-1';
        title.textContent = `Application Review: ${meta?.title || scheme.name || scheme.code}`;

        const sub = document.createElement('p');
        sub.className = 'text-muted';
        sub.textContent = 'Please review your identity credentials and enter required declarations before submitting.';

        header.appendChild(badge);
        header.appendChild(title);
        header.appendChild(sub);
        formContainer.appendChild(header);

        // Conflict notification banner (for 409)
        const conflictBanner = document.createElement('div');
        conflictBanner.id = 'applyConflictBanner';
        conflictBanner.className = 'alert alert-warning mb-4';
        conflictBanner.style.display = 'none';
        formContainer.appendChild(conflictBanner);

        // General Form Error
        const generalError = document.createElement('div');
        generalError.id = 'applyGeneralError';
        generalError.className = 'alert alert-danger mb-4';
        generalError.style.display = 'none';
        formContainer.appendChild(generalError);

        const form = document.createElement('form');
        form.id = 'applicationSubmissionForm';
        form.noValidate = true;

        // Step 1: Applicant Profile Review Box
        const profileBox = document.createElement('div');
        profileBox.className = 'card-box mb-4';

        const pTitle = document.createElement('h4');
        pTitle.className = 'mb-3';
        pTitle.textContent = '1. Verified Applicant Credentials';
        profileBox.appendChild(pTitle);

        const pGrid = document.createElement('div');
        pGrid.className = 'row g-3';

        const citizenData = citizenVault?.citizen || {};

        const addReviewField = (label, value) => {
            const col = document.createElement('div');
            col.className = 'col-md-6 mb-3';
            const lbl = document.createElement('label');
            lbl.className = 'text-muted small d-block';
            lbl.textContent = label;
            const val = document.createElement('input');
            val.type = 'text';
            val.className = 'form-input form-input-disabled bg-light';
            val.value = value || '—';
            val.disabled = true;
            col.appendChild(lbl);
            col.appendChild(val);
            pGrid.appendChild(col);
        };

        addReviewField('Full Name (as registered)', citizenData.full_name || session.name);
        addReviewField('Registered Mobile Number', citizenData.phone || session.phone);
        addReviewField('Postal Pincode', citizenData.pincode);
        addReviewField('Preferred Communication Language', citizenData.preferred_lang?.toUpperCase() || getLanguage().toUpperCase());

        profileBox.appendChild(pGrid);
        form.appendChild(profileBox);

        // Step 2: Vault Certificates Linked
        const docsBox = document.createElement('div');
        docsBox.className = 'card-box mb-4';

        const dTitle = document.createElement('h4');
        dTitle.className = 'mb-3';
        dTitle.textContent = '2. Linked Digital Vault Certificates';
        docsBox.appendChild(dTitle);

        const dList = document.createElement('div');
        dList.className = 'vault-docs-review-list';

        const vaultDocs = citizenVault?.documents || [];
        const vaultMap = new Map(vaultDocs.map(d => [d.doc_type, d]));

        (scheme.required_docs || []).forEach(dt => {
            const item = document.createElement('div');
            item.className = 'd-flex justify-content-between align-items-center p-3 mb-2 border rounded bg-light';

            const name = document.createElement('span');
            name.textContent = dt.replace(/_/g, ' ').toUpperCase() + ' Certificate';

            const docRecord = vaultMap.get(dt);
            const status = document.createElement('span');
            if (docRecord && docRecord.status === 'VERIFIED') {
                status.className = 'badge bg-success text-white';
                status.textContent = '✓ Verified in Vault';
            } else {
                status.className = 'badge bg-warning text-dark';
                status.textContent = '⚠️ Missing / Not Verified';
            }

            item.appendChild(name);
            item.appendChild(status);
            dList.appendChild(item);
        });

        docsBox.appendChild(dList);
        form.appendChild(docsBox);

        // Step 3: Scheme User Inputs
        const userInputs = scheme.user_inputs || [];
        const inputsBox = document.createElement('div');
        inputsBox.className = 'card-box mb-4';

        const iTitle = document.createElement('h4');
        iTitle.className = 'mb-3';
        iTitle.textContent = '3. Scheme Declarations & Parameters';
        inputsBox.appendChild(iTitle);

        if (userInputs.length === 0) {
            const noInputs = document.createElement('p');
            noInputs.className = 'text-muted small mb-0';
            noInputs.textContent = 'No additional declarations required for this scheme. All criteria are verified automatically from your vault.';
            inputsBox.appendChild(noInputs);
        } else {
            userInputs.forEach(u => {
                const fieldName = typeof u === 'string' ? u : u.field;
                const fieldType = typeof u === 'object' ? u.type : (fieldName.includes('count') ? 'integer' : 'string');

                const group = document.createElement('div');
                group.className = 'form-group mb-3';
                group.setAttribute('data-field-group', fieldName);

                const label = document.createElement('label');
                label.className = 'form-label';
                label.textContent = fieldName.replace(/_/g, ' ').toUpperCase() + ' *';
                group.appendChild(label);

                if (fieldType === 'boolean') {
                    const checkWrap = document.createElement('div');
                    checkWrap.className = 'form-check';
                    const check = document.createElement('input');
                    check.type = 'checkbox';
                    check.className = 'form-check-input';
                    check.id = `apply_${fieldName}`;
                    check.name = fieldName;
                    const checkLabel = document.createElement('label');
                    checkLabel.className = 'form-check-label';
                    checkLabel.setAttribute('for', `apply_${fieldName}`);
                    checkLabel.textContent = `I confirm declaration for ${fieldName.replace(/_/g, ' ')}`;
                    checkWrap.appendChild(check);
                    checkWrap.appendChild(checkLabel);
                    group.appendChild(checkWrap);
                } else {
                    const input = document.createElement('input');
                    input.type = fieldType === 'integer' ? 'number' : 'text';
                    input.className = 'form-input';
                    input.id = `apply_${fieldName}`;
                    input.name = fieldName;
                    input.required = true;
                    if (fieldType === 'integer') {
                        input.min = String(u.min ?? 0);
                        if (u.max) input.max = String(u.max);
                    }
                    input.placeholder = `Enter ${fieldName.replace(/_/g, ' ')}`;
                    group.appendChild(input);
                }

                const errEl = document.createElement('div');
                errEl.className = 'field-error text-danger small mt-1';
                errEl.id = `err_${fieldName}`;
                group.appendChild(errEl);

                inputsBox.appendChild(group);
            });
        }

        form.appendChild(inputsBox);

        // Step 4: Consent Acknowledgment & Submit Actions
        const submitBox = document.createElement('div');
        submitBox.className = 'card-box mb-4';

        const consentWrap = document.createElement('div');
        consentWrap.className = 'form-check mb-4';

        const consentCheck = document.createElement('input');
        consentCheck.type = 'checkbox';
        consentCheck.className = 'form-check-input';
        consentCheck.id = 'applyConsentCheck';
        consentCheck.required = true;

        const consentLabel = document.createElement('label');
        consentLabel.className = 'form-check-label';
        consentLabel.setAttribute('for', 'applyConsentCheck');
        consentLabel.textContent = `I hereby authorize the Department and JANASEVA AI to access and verify my vault certificates for the purpose of '${scheme.domain || 'welfare'}' application processing.`;

        consentWrap.appendChild(consentCheck);
        consentWrap.appendChild(consentLabel);
        submitBox.appendChild(consentWrap);

        const actionsBar = document.createElement('div');
        actionsBar.className = 'd-flex gap-3 align-items-center';

        const submitBtn = document.createElement('button');
        submitBtn.type = 'submit';
        submitBtn.id = 'submitFinalAppBtn';
        submitBtn.className = 'btn btn-primary btn-lg';
        submitBtn.textContent = 'Submit Formal Application &rarr;';

        const cancelLink = document.createElement('a');
        cancelLink.href = `/schemes/${encodeURIComponent(scheme.code)}`;
        cancelLink.className = 'btn btn-secondary';
        cancelLink.textContent = 'Cancel';

        actionsBar.appendChild(submitBtn);
        actionsBar.appendChild(cancelLink);
        submitBox.appendChild(actionsBar);

        form.appendChild(submitBox);

        form.addEventListener('submit', (e) => handleFormSubmit(e, form, submitBtn, conflictBanner, generalError));
        formContainer.appendChild(form);
    }

    async function handleFormSubmit(e, form, submitBtn, conflictBanner, generalError) {
        e.preventDefault();
        conflictBanner.style.display = 'none';
        conflictBanner.innerHTML = '';
        generalError.style.display = 'none';
        generalError.textContent = '';

        // Clear all previous field errors and field highlights
        form.querySelectorAll('.field-error').forEach(el => { el.textContent = ''; });
        form.querySelectorAll('.form-input, .form-check-input').forEach(el => { el.classList.remove('is-invalid'); });

        const consentCheck = document.getElementById('applyConsentCheck');
        if (consentCheck && !consentCheck.checked) {
            generalError.textContent = 'Please confirm the statutory consent authorization before submitting.';
            generalError.style.display = 'block';
            consentCheck.classList.add('is-invalid');
            consentCheck.focus();
            return;
        }

        // Collect ONLY defined scheme user_inputs for form_data
        const allowedUserInputs = scheme.user_inputs || [];
        const allowedKeys = new Set(allowedUserInputs.map(u => (typeof u === 'string' ? u : u.field)));
        const formDataPayload = {};

        const rawFormData = new FormData(form);
        allowedKeys.forEach(key => {
            const val = rawFormData.get(key);
            if (val === 'on') {
                formDataPayload[key] = true;
            } else if (val !== null && val !== undefined) {
                const trimmed = String(val).trim();
                if (!isNaN(Number(trimmed)) && trimmed !== '') {
                    formDataPayload[key] = Number(trimmed);
                } else {
                    formDataPayload[key] = trimmed;
                }
            }
        });

        submitBtn.disabled = true;
        submitBtn.textContent = 'Validating & Submitting Application...';

        const submitWithFreshKey = async () => {
            const currentIdempotencyKey = idempotencyKey();
            return await apiFetch('/api/v1/applications', {
                method: 'POST',
                idempotencyKey: currentIdempotencyKey,
                body: {
                    citizen_id: session.citizen_id,
                    scheme_code: scheme.code,
                    domain: scheme.domain || 'welfare',
                    form_data: formDataPayload,
                },
            });
        };

        try {
            const res = await submitWithFreshKey();
            showToast(`Application successfully submitted! Ref: ${res.ref_no}`, 'success');
            window.location.href = `/applications/${encodeURIComponent(res.ref_no)}`;
        } catch (err) {
            // Handle 409 Conflict (active application already exists)
            if (err.status === 409) {
                const details = err.details || {};
                const refNo = details.ref_no || (typeof err.message === 'string' && (err.message.match(/APP-[A-Za-z0-9-_]+/) || [])[0]);
                const status = details.status || 'ACTIVE';

                conflictBanner.innerHTML = '';
                const alertMsg = document.createElement('div');
                alertMsg.className = 'd-flex align-items-center justify-content-between flex-wrap gap-2';

                const textSpan = document.createElement('span');
                textSpan.textContent = `An active application for this scheme already exists: ${refNo ? refNo + ' (' + status + ')' : err.message}`;
                alertMsg.appendChild(textSpan);

                if (refNo) {
                    const trackLink = document.createElement('a');
                    trackLink.href = `/applications/${encodeURIComponent(refNo)}`;
                    trackLink.className = 'btn btn-sm btn-primary';
                    trackLink.textContent = 'View Existing Application →';
                    alertMsg.appendChild(trackLink);
                }

                conflictBanner.appendChild(alertMsg);
                conflictBanner.style.display = 'block';
                conflictBanner.scrollIntoView({ behavior: 'smooth' });
            }
            // Handle 403 Consent Required
            else if (err.status === 403 && (err.message.includes('Consent') || err.message.includes('consent'))) {
                const domain = scheme.domain || 'welfare';
                const granted = await showConfirm(
                    'Statutory Consent Required',
                    `You must grant consent to share your vault documents for '${domain}' applications. Authorize now?`,
                    { confirmText: 'Grant Consent', cancelText: 'Cancel' }
                );

                if (granted) {
                    try {
                        await apiFetch(`/api/v1/citizens/${session.citizen_id}/consent`, {
                            method: 'POST',
                            body: { purpose: domain },
                        });
                        showToast('Consent registered! Re-submitting application...', 'info');
                        const res = await submitWithFreshKey();
                        showToast(`Application submitted! Ref: ${res.ref_no}`, 'success');
                        window.location.href = `/applications/${encodeURIComponent(res.ref_no)}`;
                        return;
                    } catch (consentErr) {
                        generalError.textContent = consentErr.message || 'Consent failed.';
                        generalError.style.display = 'block';
                    }
                }
            }
            // Handle 422 Unprocessable Entity (validation errors)
            else if (err.status === 422) {
                generalError.textContent = 'Please check the highlighted declaration fields and correct the values.';
                generalError.style.display = 'block';

                const details = Array.isArray(err.details) ? err.details : (err.details ? [err.details] : []);
                details.forEach(d => {
                    const field = d.field || d.loc?.[d.loc.length - 1];
                    if (field) {
                        const inputEl = document.getElementById(`apply_${field}`);
                        const errEl = document.getElementById(`err_${field}`);
                        if (inputEl) inputEl.classList.add('is-invalid');
                        if (errEl) errEl.textContent = d.message || d.msg || 'Invalid value.';
                    }
                });
            } else {
                generalError.textContent = err.message || 'Submission failed. Please try again.';
                generalError.style.display = 'block';
            }
        } finally {
            submitBtn.disabled = false;
            submitBtn.textContent = 'Submit Formal Application →';
        }
    }

    await loadApplicationView();
});
