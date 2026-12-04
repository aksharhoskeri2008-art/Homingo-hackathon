// JANASEVA AI - Karnataka Shop & Commercial Establishments Registration
import { apiFetch, getSession, idempotencyKey } from '../api.js';
import {
    renderStatusBadge,
    formatCriterionExpected,
    formatCriterionActual,
    resolveCriterionSource,
} from '../format.js';
import { renderErrorPanel, showLoading, hideLoading, showToast } from '../ui.js';
import { getLanguage, t } from '../i18n.js';
import { loadSchemeMeta, schemeTitle, schemeDescription } from '../scheme_meta.js';

let allShopSchemes = [];
let activeScheme = null;
let verifiedDocTypes = new Set();
let vaultDocuments = [];
let isCitizenSession = false;
let activeCitizenId = null;
let vaultLoadError = null;

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    isCitizenSession = Boolean(session && session.role === 'citizen' && session.citizen_id);
    activeCitizenId = isCitizenSession ? session.citizen_id : null;

    await loadSchemeMeta();
    await loadInitialData();

    window.addEventListener('languagechange', () => {
        if (allShopSchemes.length > 0 && activeScheme) {
            const lang = getLanguage();
            const prevValues = getCollectedFormData();
            renderSchemeCards(lang);
            renderRequiredDocs(activeScheme);
            renderDynamicInputs(activeScheme, lang, prevValues);
            setupEligibilityCheckButton(lang);
        }
    });
});

async function loadInitialData() {
    const schemesList = document.getElementById('shopSchemesList');
    const docsContainer = document.getElementById('shopRequiredDocsList');
    const inputsContainer = document.getElementById('dynamicFormFieldsContainer');
    const lang = getLanguage();

    if (schemesList) showLoading(schemesList, 'Loading commercial trade licence categories...');
    if (docsContainer) showLoading(docsContainer, 'Loading required vault certificates...');
    if (inputsContainer) showLoading(inputsContainer, 'Loading commercial enterprise form...');

    let schemesRes;
    try {
        schemesRes = await apiFetch('/api/v1/schemes');
    } catch (err) {
        if (schemesList) renderErrorPanel(schemesList, err, () => loadInitialData());
        if (docsContainer) renderErrorPanel(docsContainer, err, () => loadInitialData());
        if (inputsContainer) renderErrorPanel(inputsContainer, err, () => loadInitialData());
        return;
    }

    if (schemesList) hideLoading(schemesList);
    if (docsContainer) hideLoading(docsContainer);
    if (inputsContainer) hideLoading(inputsContainer);

    // Filter schemes with domain === 'shop'
    allShopSchemes = Array.isArray(schemesRes)
        ? schemesRes.filter(s => s.domain === 'shop')
        : [];

    // Collect verified documents from vault only when signed in as a citizen
    verifiedDocTypes.clear();
    vaultDocuments = [];
    vaultLoadError = null;

    if (isCitizenSession && activeCitizenId) {
        try {
            const vaultRes = await apiFetch(`/api/v1/citizens/${activeCitizenId}/vault`);
            vaultDocuments = (vaultRes && Array.isArray(vaultRes.documents)) ? vaultRes.documents : [];
            vaultDocuments.forEach(doc => {
                if (doc.status === 'VERIFIED') {
                    verifiedDocTypes.add(doc.doc_type);
                }
            });
        } catch (vaultErr) {
            vaultLoadError = vaultErr?.message || 'Unable to verify Document Vault status right now.';
        }
    }

    if (allShopSchemes.length === 0) {
        if (schemesList) {
            schemesList.innerHTML = '<p class="empty-state">No commercial trade licence schemes available at this time.</p>';
        }
        if (docsContainer) {
            docsContainer.innerHTML = '<p class="empty-state">Select a commercial category to view required certificates.</p>';
        }
        if (inputsContainer) {
            inputsContainer.innerHTML = '<p class="empty-state">No commercial enterprise form fields available.</p>';
        }
        return;
    }

    // Render scheme options and select first category by default
    renderSchemeCards(lang);
    selectScheme(allShopSchemes[0], lang);
}

function renderSchemeCards(lang) {
    const container = document.getElementById('shopSchemesList');
    if (!container) return;
    container.innerHTML = '';

    allShopSchemes.forEach(scheme => {
        const item = document.createElement('div');
        item.className = `shop-scheme-card border rounded p-3 cursor-pointer ${activeScheme && activeScheme.code === scheme.code ? 'border-primary bg-light' : ''}`;
        item.style.cursor = 'pointer';
        item.style.transition = 'all 0.15s ease';

        const radioRow = document.createElement('div');
        radioRow.className = 'd-flex align-items-center gap-2 mb-1';

        const radio = document.createElement('input');
        radio.type = 'radio';
        radio.name = 'shopSchemeRadio';
        radio.id = `scheme_${scheme.code}`;
        radio.checked = activeScheme && activeScheme.code === scheme.code;

        const label = document.createElement('label');
        label.htmlFor = `scheme_${scheme.code}`;
        label.style.fontWeight = '700';
        label.style.fontSize = '1.05rem';
        label.style.cursor = 'pointer';
        label.textContent = schemeTitle(scheme, lang);

        radioRow.appendChild(radio);
        radioRow.appendChild(label);
        item.appendChild(radioRow);

        const descP = document.createElement('p');
        descP.className = 'text-muted m-0';
        descP.style.fontSize = '0.85rem';
        descP.textContent = schemeDescription(scheme, lang) || scheme.name;
        item.appendChild(descP);

        item.addEventListener('click', () => {
            selectScheme(scheme, getLanguage());
        });

        container.appendChild(item);
    });
}

function selectScheme(scheme, lang) {
    activeScheme = scheme;
    renderSchemeCards(lang);
    renderRequiredDocs(scheme);
    renderDynamicInputs(scheme, lang);

    // Hide any previous eligibility results
    const resultSec = document.getElementById('shopEligibilityResultSection');
    const confirmSec = document.getElementById('shopConfirmationSection');
    if (resultSec) resultSec.style.display = 'none';
    if (confirmSec) confirmSec.style.display = 'none';

    setupEligibilityCheckButton(lang);
}

function renderRequiredDocs(scheme) {
    const docsContainer = document.getElementById('shopRequiredDocsList');
    if (!docsContainer) return;
    docsContainer.innerHTML = '';

    const reqDocs = Array.isArray(scheme.required_docs) ? scheme.required_docs : [];

    if (reqDocs.length === 0) {
        const noneMsg = document.createElement('p');
        noneMsg.className = 'text-muted m-0';
        noneMsg.textContent = 'No vault certificates required for this category.';
        docsContainer.appendChild(noneMsg);
        return;
    }

    if (isCitizenSession && vaultLoadError) {
        const warnBanner = document.createElement('div');
        warnBanner.className = 'alert-banner alert-warning w-100 mb-2 d-flex justify-content-between align-items-center flex-wrap gap-2';
        const warnText = document.createElement('span');
        warnText.textContent = `Could not load your Document Vault (${vaultLoadError}). Required certificates are listed below.`;
        const retryBtn = document.createElement('button');
        retryBtn.type = 'button';
        retryBtn.className = 'btn btn-outline btn-sm';
        retryBtn.textContent = t('action.retry') || 'Retry';
        retryBtn.addEventListener('click', () => loadInitialData());
        warnBanner.appendChild(warnText);
        warnBanner.appendChild(retryBtn);
        docsContainer.appendChild(warnBanner);
    }

    reqDocs.forEach(dt => {
        const docLabel = dt.replace(/_/g, ' ').toUpperCase();
        const badge = document.createElement('div');

        if (!isCitizenSession) {
            badge.className = 'badge p-2 badge-secondary';
            badge.style.display = 'inline-flex';
            badge.style.alignItems = 'center';
            badge.style.gap = '0.4rem';
            badge.style.fontSize = '0.84rem';

            const icon = document.createElement('span');
            icon.textContent = '📄';
            const text = document.createElement('span');
            text.textContent = `${docLabel} (Required)`;

            badge.appendChild(icon);
            badge.appendChild(text);
            docsContainer.appendChild(badge);
            return;
        }

        const isVerified = verifiedDocTypes.has(dt);
        badge.className = `badge p-2 ${isVerified ? 'badge-success' : 'badge-warning'}`;
        badge.style.display = 'inline-flex';
        badge.style.alignItems = 'center';
        badge.style.gap = '0.4rem';
        badge.style.fontSize = '0.84rem';

        const icon = document.createElement('span');
        icon.textContent = isVerified ? '✓' : '⚠️';

        const text = document.createElement('span');
        text.textContent = isVerified
            ? `${docLabel} (Verified in Vault)`
            : `${docLabel} (Missing / Required)`;

        badge.appendChild(icon);
        badge.appendChild(text);

        if (!isVerified) {
            const uploadLink = document.createElement('a');
            uploadLink.href = '/documents';
            uploadLink.className = 'btn btn-outline btn-sm ms-2';
            uploadLink.style.padding = '0.1rem 0.4rem';
            uploadLink.style.fontSize = '0.75rem';
            uploadLink.textContent = 'Upload Now';
            badge.appendChild(uploadLink);
        }

        docsContainer.appendChild(badge);
    });

    if (!isCitizenSession) {
        const guidance = document.createElement('div');
        guidance.className = 'alert-banner alert-info w-100 mt-2 mb-0 d-flex justify-content-between align-items-center flex-wrap gap-2';

        const msg = document.createElement('span');
        msg.textContent = 'Sign in with your citizen account to verify whether these certificates are already active in your Document Vault.';

        const signInLink = document.createElement('a');
        signInLink.href = '/login?next=/shop';
        signInLink.className = 'btn btn-primary btn-sm';
        signInLink.textContent = 'Sign In to Verify Vault →';

        guidance.appendChild(msg);
        guidance.appendChild(signInLink);
        docsContainer.appendChild(guidance);
    }
}

function renderDynamicInputs(scheme, lang, prevValues = {}) {
    const container = document.getElementById('dynamicFormFieldsContainer');
    if (!container) return;
    container.innerHTML = '';

    const inputs = Array.isArray(scheme.user_inputs) ? scheme.user_inputs : [];

    if (inputs.length === 0) {
        const emptyMsg = document.createElement('p');
        emptyMsg.className = 'text-muted m-0';
        emptyMsg.textContent = 'No additional commercial enterprise declarations required for this category.';
        container.appendChild(emptyMsg);
        return;
    }

    inputs.forEach(inp => {
        const formGroup = document.createElement('div');
        formGroup.className = 'form-group';

        const label = document.createElement('label');
        label.htmlFor = `input_${inp.field}`;
        label.style.fontWeight = '600';
        label.style.fontSize = '0.9rem';

        // Friendly field labels
        let fieldName = inp.field.replace(/_/g, ' ');
        if (inp.field === 'shop_name') fieldName = t('shop.field_shop_name');
        else if (inp.field === 'employee_count') fieldName = t('shop.field_employee_count');
        else if (inp.field === 'commercial_zone') fieldName = t('shop.field_commercial_zone');

        label.textContent = fieldName;

        if (inp.field === 'employee_count' || inp.field === 'commercial_zone') {
            const auditBadge = document.createElement('span');
            auditBadge.className = 'badge badge-secondary ms-2';
            auditBadge.style.fontSize = '0.72rem';
            auditBadge.textContent = 'Self-declared • Officer will verify';
            label.appendChild(auditBadge);
        }

        formGroup.appendChild(label);

        if (inp.type === 'boolean') {
            const checkWrap = document.createElement('div');
            checkWrap.className = 'form-check mt-1';

            const checkbox = document.createElement('input');
            checkbox.type = 'checkbox';
            checkbox.className = 'form-check-input';
            checkbox.id = `input_${inp.field}`;
            checkbox.name = inp.field;
            if (typeof prevValues[inp.field] === 'boolean') {
                checkbox.checked = prevValues[inp.field];
            }

            const checkLabel = document.createElement('label');
            checkLabel.className = 'form-check-label ms-2';
            checkLabel.htmlFor = `input_${inp.field}`;
            checkLabel.textContent = 'I confirm this commercial establishment is located in an authorized commercial zone.';

            checkWrap.appendChild(checkbox);
            checkWrap.appendChild(checkLabel);
            formGroup.appendChild(checkWrap);
        } else if (inp.type === 'integer') {
            const numInput = document.createElement('input');
            numInput.type = 'number';
            numInput.className = 'form-control mt-1';
            numInput.id = `input_${inp.field}`;
            numInput.name = inp.field;
            numInput.placeholder = 'e.g. 4';
            if (typeof inp.min === 'number') numInput.min = String(inp.min);
            if (typeof inp.max === 'number') numInput.max = String(inp.max);
            if (prevValues[inp.field] !== undefined && prevValues[inp.field] !== '') {
                numInput.value = String(prevValues[inp.field]);
            }
            numInput.required = true;
            formGroup.appendChild(numInput);
        } else {
            const textInput = document.createElement('input');
            textInput.type = 'text';
            textInput.className = 'form-control mt-1';
            textInput.id = `input_${inp.field}`;
            textInput.name = inp.field;
            textInput.placeholder = 'Enter registered trade name';
            if (typeof inp.min_length === 'number') textInput.minLength = inp.min_length;
            if (typeof inp.max_length === 'number') textInput.maxLength = inp.max_length;
            if (typeof prevValues[inp.field] === 'string' && prevValues[inp.field]) {
                textInput.value = prevValues[inp.field];
            }
            textInput.required = true;
            formGroup.appendChild(textInput);
        }

        container.appendChild(formGroup);
    });
}

function getCollectedFormData() {
    if (!activeScheme) return {};
    const inputs = Array.isArray(activeScheme.user_inputs) ? activeScheme.user_inputs : [];
    const data = {};

    for (const inp of inputs) {
        const el = document.getElementById(`input_${inp.field}`);
        if (!el) continue;

        if (inp.type === 'boolean') {
            data[inp.field] = el.checked;
        } else if (inp.type === 'integer') {
            data[inp.field] = Number(el.value) || 0;
        } else {
            data[inp.field] = el.value.trim();
        }
    }
    return data;
}

function renderGuestEligibilityPrompt() {
    const resultSec = document.getElementById('shopEligibilityResultSection');
    const cardBox = document.getElementById('shopEligibilityCard');
    const applyAction = document.getElementById('shopApplyActionContainer');

    if (resultSec) resultSec.style.display = 'block';
    if (applyAction) applyAction.style.display = 'none';
    if (!cardBox) return;

    cardBox.innerHTML = '';
    const box = document.createElement('div');
    box.className = 'alert-banner alert-info p-3 mb-0 border rounded';

    const title = document.createElement('strong');
    title.className = 'd-block mb-1';
    title.textContent = 'Sign In Required for Vault Verification & Filing';

    const desc = document.createElement('p');
    desc.className = 'mb-3';
    desc.textContent = 'Checking eligibility and submitting your Form A shop registration requires verifying your Aadhaar and Shop Lease certificates from your Citizen Document Vault.';

    const loginBtn = document.createElement('a');
    loginBtn.href = '/login?next=/shop';
    loginBtn.className = 'btn btn-primary btn-sm';
    loginBtn.textContent = 'Sign In to Check Eligibility →';

    box.appendChild(title);
    box.appendChild(desc);
    box.appendChild(loginBtn);
    cardBox.appendChild(box);
    resultSec?.scrollIntoView({ behavior: 'smooth' });
}

function setupEligibilityCheckButton(lang) {
    const checkBtn = document.getElementById('checkShopEligibilityBtn');
    if (!checkBtn) return;

    // Replace with fresh clone to clear previous listeners
    const freshBtn = checkBtn.cloneNode(true);
    checkBtn.parentNode.replaceChild(freshBtn, checkBtn);

    freshBtn.addEventListener('click', async () => {
        if (!isCitizenSession || !activeCitizenId) {
            renderGuestEligibilityPrompt();
            return;
        }

        const formData = getCollectedFormData();

        // Local basic validation
        if (formData.shop_name !== undefined && formData.shop_name.length < 2) {
            const resultSec = document.getElementById('shopEligibilityResultSection');
            const cardBox = document.getElementById('shopEligibilityCard');
            const applyAction = document.getElementById('shopApplyActionContainer');
            if (resultSec) resultSec.style.display = 'block';
            if (applyAction) applyAction.style.display = 'none';
            if (cardBox) {
                cardBox.innerHTML = '';
                const warn = document.createElement('div');
                warn.className = 'alert-banner alert-warning p-3 mb-0 border rounded';
                warn.textContent = 'Please enter a valid shop/trade name (minimum 2 characters).';
                cardBox.appendChild(warn);
            }
            showToast('Please enter a valid shop/trade name (minimum 2 characters).', 'warning');
            return;
        }

        freshBtn.disabled = true;
        freshBtn.textContent = 'Evaluating Eligibility...';

        const resultSec = document.getElementById('shopEligibilityResultSection');
        const cardBox = document.getElementById('shopEligibilityCard');
        const applyAction = document.getElementById('shopApplyActionContainer');

        if (resultSec) resultSec.style.display = 'block';
        if (cardBox) cardBox.innerHTML = '<p class="text-muted m-0">Checking vault certificates and rule thresholds...</p>';
        if (applyAction) applyAction.style.display = 'none';

        try {
            // Record consent for shop purpose if required
            try {
                await apiFetch(`/api/v1/citizens/${activeCitizenId}/consent`, {
                    method: 'POST',
                    body: { purpose: 'shop' },
                });
            } catch {
                // ignore if already granted
            }

            // POST /api/v1/shops/check
            const res = await apiFetch('/api/v1/shops/check', {
                method: 'POST',
                body: {
                    citizen_id: activeCitizenId,
                    scheme_code: activeScheme.code,
                    extra_inputs: formData,
                },
            });

            freshBtn.disabled = false;
            freshBtn.textContent = t('shop.check_btn');

            renderEligibilityResult(res, activeCitizenId, formData, lang);
        } catch (err) {
            freshBtn.disabled = false;
            freshBtn.textContent = t('shop.check_btn');
            if (cardBox) renderErrorPanel(cardBox, err, () => freshBtn.click());
        }
    });
}

function renderEligibilityResult(res, citizenId, formData, lang) {
    const cardBox = document.getElementById('shopEligibilityCard');
    const applyAction = document.getElementById('shopApplyActionContainer');
    if (!cardBox) return;

    cardBox.innerHTML = '';

    const statusHeader = document.createElement('div');
    statusHeader.className = 'd-flex align-items-center justify-content-between mb-3';

    const statusTitle = document.createElement('h4');
    statusTitle.className = 'm-0';
    statusTitle.textContent = `Eligibility Status: ${res.status}`;

    const badgeWrap = document.createElement('div');
    badgeWrap.innerHTML = renderStatusBadge(res.status);

    statusHeader.appendChild(statusTitle);
    statusHeader.appendChild(badgeWrap);
    cardBox.appendChild(statusHeader);

    // MISSING_DOCS
    if (res.status === 'MISSING_DOCS') {
        const msg = document.createElement('div');
        msg.className = 'alert-banner alert-danger p-3 mb-3 border rounded';

        const strong = document.createElement('strong');
        strong.textContent = 'Missing Required Documents in Vault:';
        msg.appendChild(strong);

        const ul = document.createElement('ul');
        ul.className = 'mt-2 mb-2';
        const missing = Array.isArray(res.missing_docs) ? res.missing_docs : [];
        missing.forEach(d => {
            const li = document.createElement('li');
            li.textContent = d.replace(/_/g, ' ').toUpperCase();
            ul.appendChild(li);
        });
        msg.appendChild(ul);

        const uploadBtn = document.createElement('a');
        uploadBtn.href = '/documents';
        uploadBtn.className = 'btn btn-primary btn-sm';
        uploadBtn.textContent = 'Upload Documents to Vault →';
        msg.appendChild(uploadBtn);

        cardBox.appendChild(msg);
        if (applyAction) applyAction.style.display = 'none';
        return;
    }

    // NEEDS_INPUT
    if (res.status === 'NEEDS_INPUT') {
        const msg = document.createElement('div');
        msg.className = 'alert-banner alert-warning p-3 mb-3 border rounded';
        msg.textContent = 'Additional inputs required. Please verify the commercial details form above.';
        cardBox.appendChild(msg);
        if (applyAction) applyAction.style.display = 'none';
        return;
    }

    // OFFICER_REVIEW or APPROVED
    if (res.status === 'OFFICER_REVIEW' || res.status === 'APPROVED' || res.status === 'AUTO_APPROVED') {
        const explanationBox = document.createElement('div');
        explanationBox.className = 'alert-banner alert-info p-3 mb-3 border rounded';
        explanationBox.style.background = '#f0f9ff';
        explanationBox.style.borderColor = '#bae6fd';

        const strong = document.createElement('strong');
        strong.textContent = res.status === 'OFFICER_REVIEW'
            ? 'Eligible for Officer Review & Statutory Inspection'
            : 'Pre-Approved for Commercial Trade Licence';
        explanationBox.appendChild(strong);

        const p = document.createElement('p');
        p.className = 'm-0 mt-1';
        p.style.fontSize = '0.9rem';
        p.textContent = res.status === 'OFFICER_REVIEW'
            ? 'Your property documents satisfy area criteria. Since employee headcount and commercial zoning are self-declared, your application will undergo mandatory field verification by a municipal labour officer with these fields before licence issuance.'
            : 'All criteria and document validations have been successfully completed.';
        explanationBox.appendChild(p);

        cardBox.appendChild(explanationBox);

        // Render criteria pass breakdown
        const criteriaList = (res.details?.criteria_results || res.criteria || []);
        if (Array.isArray(criteriaList) && criteriaList.length > 0) {
            const criteriaSection = document.createElement('div');
            criteriaSection.className = 'criteria-breakdown mt-3';

            const critTitle = document.createElement('strong');
            critTitle.style.fontSize = '0.88rem';
            critTitle.textContent = 'Evaluation Criteria Breakdown:';
            criteriaSection.appendChild(critTitle);

            const critUl = document.createElement('ul');
            critUl.className = 'mt-2 mb-3 list-unstyled';

            criteriaList.forEach(c => {
                const li = document.createElement('li');
                li.className = 'd-flex align-items-start gap-2 mb-2 p-2 border rounded bg-white';
                li.style.fontSize = '0.85rem';

                const icon = document.createElement('span');
                icon.textContent = c.passed ? '✓' : '✕';
                icon.style.color = c.passed ? '#15803d' : '#b91c1c';
                icon.style.fontWeight = 'bold';
                icon.style.fontSize = '1rem';

                const content = document.createElement('div');
                const fieldTitle = document.createElement('strong');
                fieldTitle.textContent = (c.field || 'Criterion').replace(/_/g, ' ').toUpperCase();

                const meta = document.createElement('div');
                meta.className = 'text-muted small';
                const reqStr = formatCriterionExpected(c.expected, c.field);
                const actStr = formatCriterionActual(c.actual, c.field);
                const sourceStr = resolveCriterionSource(c, vaultDocuments);

                let text = `Requirement: ${reqStr} • Actual: ${actStr} • Source: ${sourceStr}`;
                if (c.reason) {
                    text += ` • ${c.reason}`;
                }
                meta.textContent = text;

                content.appendChild(fieldTitle);
                content.appendChild(meta);

                li.appendChild(icon);
                li.appendChild(content);
                critUl.appendChild(li);
            });

            criteriaSection.appendChild(critUl);
            cardBox.appendChild(criteriaSection);
        }

        // Enable Submit Application CTA
        if (applyAction) {
            applyAction.style.display = 'block';
            setupApplyButton(citizenId, formData, lang);
        }
    }
}

function setupApplyButton(citizenId, formData, lang) {
    const applyBtn = document.getElementById('submitShopAppBtn');
    if (!applyBtn) return;

    // Replace with clone to clear older event listeners
    const freshBtn = applyBtn.cloneNode(true);
    applyBtn.parentNode.replaceChild(freshBtn, applyBtn);

    freshBtn.addEventListener('click', async () => {
        freshBtn.disabled = true;
        freshBtn.textContent = 'Submitting Registration...';

        const confirmSec = document.getElementById('shopConfirmationSection');

        try {
            const key = idempotencyKey();
            const res = await apiFetch('/api/v1/applications', {
                method: 'POST',
                idempotencyKey: key,
                body: {
                    citizen_id: citizenId,
                    scheme_code: activeScheme.code,
                    domain: activeScheme.domain || 'shop',
                    form_data: formData,
                },
            });

            freshBtn.disabled = false;
            freshBtn.textContent = t('shop.apply_btn');

            renderApplicationConfirmation(res, lang);
        } catch (err) {
            freshBtn.disabled = false;
            freshBtn.textContent = t('shop.apply_btn');

            if (err.status === 409) {
                // Link to existing application
                renderApplicationConflict(err, lang);
            } else {
                const cardBox = document.getElementById('shopEligibilityCard');
                if (cardBox) renderErrorPanel(cardBox, err);
                showToast(err.message || 'Failed to submit shop registration.', 'error');
            }
        }
    });
}

function renderApplicationConfirmation(appData, lang) {
    const confirmSec = document.getElementById('shopConfirmationSection');
    if (!confirmSec) return;

    confirmSec.innerHTML = '';
    confirmSec.style.display = 'block';

    const card = document.createElement('div');
    card.className = 'card-box p-4 border-success';
    card.style.borderLeft = '6px solid #16a34a';

    const h3 = document.createElement('h3');
    h3.className = 'text-success mb-2';
    h3.textContent = '🎉 Shop Registration Submitted Successfully!';

    const p = document.createElement('p');
    p.textContent = `Your statutory trade licence application has been submitted under reference ${appData.ref_no}.`;

    const statusRow = document.createElement('div');
    statusRow.className = 'mb-3';
    statusRow.innerHTML = renderStatusBadge(appData.status);

    const note = document.createElement('p');
    note.className = 'text-muted';
    note.style.fontSize = '0.88rem';
    note.textContent = 'An officer from the municipal ward office will review your commercial zoning and lease agreement. You will receive real-time notifications on approval.';

    const link = document.createElement('a');
    link.href = `/applications/${encodeURIComponent(appData.ref_no)}`;
    link.className = 'btn btn-primary';
    link.textContent = 'Track Application Progress →';

    card.appendChild(h3);
    card.appendChild(p);
    card.appendChild(statusRow);
    card.appendChild(note);
    card.appendChild(link);

    confirmSec.appendChild(card);
    confirmSec.scrollIntoView({ behavior: 'smooth' });
}

function renderApplicationConflict(err, lang) {
    const confirmSec = document.getElementById('shopConfirmationSection');
    if (!confirmSec) return;

    confirmSec.innerHTML = '';
    confirmSec.style.display = 'block';

    const card = document.createElement('div');
    card.className = 'card-box p-4 border-warning';
    card.style.borderLeft = '6px solid #f59e0b';

    const h3 = document.createElement('h3');
    h3.textContent = 'Application Already Exists';

    const p = document.createElement('p');
    p.textContent = 'You have already filed an active application for this commercial scheme.';

    const refNo = err.details?.ref_no || err.ref_no;
    if (refNo) {
        const link = document.createElement('a');
        link.href = `/applications/${encodeURIComponent(refNo)}`;
        link.className = 'btn btn-outline';
        link.textContent = `View Application (${refNo})`;
        card.appendChild(h3);
        card.appendChild(p);
        card.appendChild(link);
    } else {
        const link = document.createElement('a');
        link.href = '/applications';
        link.className = 'btn btn-outline';
        link.textContent = 'View My Applications';
        card.appendChild(h3);
        card.appendChild(p);
        card.appendChild(link);
    }

    confirmSec.appendChild(card);
}
