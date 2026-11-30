// JANASEVA AI - Karnataka Shop & Commercial Establishments Registration
import { apiFetch, getSession, idempotencyKey } from '../api.js';
import {
    renderStatusBadge,
    formatCriterionExpected,
    formatCriterionActual,
    resolveCriterionSource,
} from '../format.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';
import { getLang, t } from '../i18n.js';
import { loadSchemeMeta, schemeTitle, schemeDescription } from '../scheme_meta.js';

let allShopSchemes = [];
let activeScheme = null;
let verifiedDocTypes = new Set();
let vaultDocuments = [];

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'citizen') {
        window.location.href = '/login';
        return;
    }

    const citizenId = session.citizen_id;
    const lang = getLang();

    await loadSchemeMeta();
    await loadInitialData(citizenId, lang);
});

async function loadInitialData(citizenId, lang) {
    const schemesList = document.getElementById('shopSchemesList');
    if (schemesList) showLoading(schemesList, 'Loading commercial trade licence categories...');

    try {
        const [schemesRes, vaultRes] = await Promise.all([
            apiFetch('/api/v1/schemes'),
            apiFetch(`/api/v1/citizens/${citizenId}/vault`),
        ]);

        if (schemesList) hideLoading(schemesList);

        // Filter schemes with domain === 'shop'
        allShopSchemes = Array.isArray(schemesRes)
            ? schemesRes.filter(s => s.domain === 'shop')
            : [];

        // Collect verified documents from vault
        verifiedDocTypes.clear();
        vaultDocuments = (vaultRes && Array.isArray(vaultRes.documents)) ? vaultRes.documents : [];
        if (vaultRes && Array.isArray(vaultRes.documents)) {
            vaultRes.documents.forEach(doc => {
                if (doc.status === 'VERIFIED') {
                    verifiedDocTypes.add(doc.doc_type);
                }
            });
        }

        if (allShopSchemes.length === 0) {
            if (schemesList) {
                schemesList.innerHTML = '<p class="empty-state">No commercial trade licence schemes available at this time.</p>';
            }
            return;
        }

        // Render scheme options
        renderSchemeCards(citizenId, lang);

        // Select first scheme by default
        selectScheme(allShopSchemes[0], citizenId, lang);
    } catch (err) {
        if (schemesList) renderErrorPanel(schemesList, err, () => loadInitialData(citizenId, lang));
    }
}

function renderSchemeCards(citizenId, lang) {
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
            selectScheme(scheme, citizenId, lang);
        });

        container.appendChild(item);
    });
}

function selectScheme(scheme, citizenId, lang) {
    activeScheme = scheme;
    renderSchemeCards(citizenId, lang);
    renderRequiredDocs(scheme);
    renderDynamicInputs(scheme, lang);

    // Hide any previous eligibility results
    const resultSec = document.getElementById('shopEligibilityResultSection');
    const confirmSec = document.getElementById('shopConfirmationSection');
    if (resultSec) resultSec.style.display = 'none';
    if (confirmSec) confirmSec.style.display = 'none';

    setupEligibilityCheckButton(citizenId, lang);
}

function renderRequiredDocs(scheme) {
    const docsContainer = document.getElementById('shopRequiredDocsList');
    if (!docsContainer) return;
    docsContainer.innerHTML = '';

    const reqDocs = Array.isArray(scheme.required_docs) ? scheme.required_docs : [];

    reqDocs.forEach(dt => {
        const isVerified = verifiedDocTypes.has(dt);
        const badge = document.createElement('div');
        badge.className = `badge p-2 ${isVerified ? 'badge-success' : 'badge-warning'}`;
        badge.style.display = 'inline-flex';
        badge.style.alignItems = 'center';
        badge.style.gap = '0.4rem';
        badge.style.fontSize = '0.84rem';

        const icon = document.createElement('span');
        icon.textContent = isVerified ? '✓' : '⚠️';

        const text = document.createElement('span');
        const docLabel = dt.replace(/_/g, ' ').toUpperCase();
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
}

function renderDynamicInputs(scheme, lang) {
    const container = document.getElementById('dynamicFormFieldsContainer');
    if (!container) return;
    container.innerHTML = '';

    const inputs = Array.isArray(scheme.user_inputs) ? scheme.user_inputs : [];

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
            textInput.required = true;
            formGroup.appendChild(textInput);
        }

        container.appendChild(formGroup);
    });
}

function getCollectedFormData() {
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

function setupEligibilityCheckButton(citizenId, lang) {
    const checkBtn = document.getElementById('checkShopEligibilityBtn');
    if (!checkBtn) return;

    // Replace with fresh clone to clear previous listeners
    const freshBtn = checkBtn.cloneNode(true);
    checkBtn.parentNode.replaceChild(freshBtn, checkBtn);

    freshBtn.addEventListener('click', async () => {
        const formData = getCollectedFormData();

        // Local basic validation
        if (formData.shop_name !== undefined && formData.shop_name.length < 2) {
            alert('Please enter a valid shop/trade name (minimum 2 characters).');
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
                await apiFetch(`/api/v1/citizens/${citizenId}/consent`, {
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
                    citizen_id: citizenId,
                    scheme_code: activeScheme.code,
                    extra_inputs: formData,
                },
            });

            freshBtn.disabled = false;
            freshBtn.textContent = t('shop.check_btn');

            renderEligibilityResult(res, citizenId, formData, lang);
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
        uploadBtn.textContent = 'Upload Documents to Vault &rarr;';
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
                alert(err.message || 'Failed to submit shop registration.');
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
    link.textContent = 'Track Application Progress &rarr;';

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
