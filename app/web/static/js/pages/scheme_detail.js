// JANASEVA AI - Scheme Detail & Interactive Eligibility Engine
import { apiFetch, getSession } from '../api.js';
import { getLanguage, t } from '../i18n.js';
import {
    renderStatusBadge,
    formatCriterionExpected,
    formatCriterionActual,
    resolveCriterionSource,
} from '../format.js';
import { renderErrorPanel, showLoading, hideLoading, showToast, showConfirm } from '../ui.js';
import {
    loadSchemeMeta,
    schemeTitle,
    schemeDescription,
    schemeBenefits,
    schemeCategory,
} from '../scheme_meta.js';

document.addEventListener('DOMContentLoaded', async () => {
    const detailContainer = document.getElementById('schemeDetailContainer');
    const pathParts = window.location.pathname.split('/');
    const code = decodeURIComponent(pathParts[pathParts.length - 1]);

    if (!code || !detailContainer) return;

    const session = getSession();
    const isCitizen = session && session.role === 'citizen';

    let scheme = null;
    let verifiedDocTypes = new Set();
    let vaultDocuments = [];

    // 1. Load Localized Metadata
    await loadSchemeMeta();

    // 2. Load Citizen Vault if authenticated
    async function loadVault() {
        if (isCitizen && session.citizen_id) {
            try {
                const vault = await apiFetch(`/api/v1/citizens/${session.citizen_id}/vault`);
                verifiedDocTypes.clear();
                vaultDocuments = vault.documents || [];
                vaultDocuments.forEach(d => {
                    if (d.status === 'VERIFIED') {
                        verifiedDocTypes.add(d.doc_type);
                    }
                });
            } catch {
                // vault empty
            }
        }
    }

    async function loadSchemeData() {
        showLoading(detailContainer, 'Loading scheme details...');
        try {
            await loadVault();
            const schemes = await apiFetch('/api/v1/schemes');
            scheme = (schemes || []).find(s => s.code === code);

            if (!scheme) {
                detailContainer.innerHTML = '';
                const errBox = document.createElement('div');
                errBox.className = 'alert alert-danger';
                errBox.textContent = `Scheme with code '${code}' not found.`;
                detailContainer.appendChild(errBox);
                return;
            }

            hideLoading(detailContainer);
            renderSchemeView();
        } catch (err) {
            renderErrorPanel(detailContainer, err, loadSchemeData);
        }
    }

    function renderSchemeView() {
        detailContainer.innerHTML = '';
        const lang = getLanguage();

        // Header Card
        const headerCard = document.createElement('div');
        headerCard.className = 'card-box mb-4';

        const topRow = document.createElement('div');
        topRow.className = 'd-flex justify-content-between align-items-center mb-2';

        const catBadge = document.createElement('span');
        catBadge.className = 'cat-badge';
        catBadge.textContent = schemeCategory(scheme, lang).toUpperCase();

        const codeBadge = document.createElement('code');
        codeBadge.className = 'scheme-code-badge';
        codeBadge.textContent = scheme.code;

        topRow.appendChild(catBadge);
        topRow.appendChild(codeBadge);
        headerCard.appendChild(topRow);

        const title = document.createElement('h1');
        title.className = 'scheme-title mb-2';
        title.textContent = schemeTitle(scheme, lang);
        headerCard.appendChild(title);

        const desc = document.createElement('p');
        desc.className = 'scheme-desc text-muted mb-4';
        desc.textContent = schemeDescription(scheme, lang);
        headerCard.appendChild(desc);

        const benefitsText = schemeBenefits(scheme, lang);
        if (benefitsText) {
            const benBox = document.createElement('div');
            benBox.className = 'scheme-benefit-box p-3 bg-light rounded mb-3';
            const benTitle = document.createElement('strong');
            benTitle.className = 'd-block text-primary mb-1';
            benTitle.textContent = 'Statutory Program Benefits:';
            const benText = document.createElement('p');
            benText.className = 'mb-0';
            benText.textContent = benefitsText;
            benBox.appendChild(benTitle);
            benBox.appendChild(benText);
            headerCard.appendChild(benBox);
        }

        detailContainer.appendChild(headerCard);

        // Required Documents Section
        const docsCard = document.createElement('div');
        docsCard.className = 'card-box mb-4';

        const docsTitle = document.createElement('h3');
        docsTitle.textContent = 'Required Verification Documents';
        docsCard.appendChild(docsTitle);

        const docsDesc = document.createElement('p');
        docsDesc.className = 'text-muted mb-3';
        docsDesc.textContent = 'These certificates are authenticated from your digital vault to verify program criteria.';
        docsCard.appendChild(docsDesc);

        const docsList = document.createElement('div');
        docsList.className = 'docs-list-group';

        const reqDocs = scheme.required_docs || [];
        reqDocs.forEach(dt => {
            const row = document.createElement('div');
            row.className = 'doc-req-item d-flex justify-content-between align-items-center p-3 mb-2 border rounded';

            const nameWrap = document.createElement('div');
            const nameEl = document.createElement('strong');
            nameEl.textContent = dt.replace(/_/g, ' ').toUpperCase() + ' Certificate';
            nameWrap.appendChild(nameEl);

            const statusWrap = document.createElement('div');
            const isVerified = verifiedDocTypes.has(dt);

            if (isVerified) {
                const badge = document.createElement('span');
                badge.className = 'badge bg-success text-white';
                badge.textContent = '✓ Verified in Vault';
                statusWrap.appendChild(badge);
            } else {
                const badge = document.createElement('span');
                badge.className = 'badge bg-warning text-dark me-2';
                badge.textContent = '⚠️ Not in Vault';
                statusWrap.appendChild(badge);

                if (isCitizen) {
                    const uploadBtn = document.createElement('a');
                    uploadBtn.href = '/documents';
                    uploadBtn.className = 'btn btn-sm btn-outline';
                    uploadBtn.textContent = 'Upload to Vault';
                    statusWrap.appendChild(uploadBtn);
                }
            }

            row.appendChild(nameWrap);
            row.appendChild(statusWrap);
            docsList.appendChild(row);
        });

        docsCard.appendChild(docsList);
        detailContainer.appendChild(docsCard);

        // Interactive Eligibility Section
        const eligCard = document.createElement('div');
        eligCard.className = 'card-box eligibility-engine-card mb-4';

        const eligHeader = document.createElement('h3');
        eligHeader.textContent = 'Deterministic Eligibility Evaluation';
        eligCard.appendChild(eligHeader);

        const eligSub = document.createElement('p');
        eligSub.className = 'text-muted mb-4';
        eligSub.textContent = 'Instantly check whether you meet all statutory thresholds with zero human bias.';
        eligCard.appendChild(eligSub);

        if (!isCitizen) {
            const loginPrompt = document.createElement('div');
            loginPrompt.className = 'alert alert-info d-flex justify-content-between align-items-center';
            const promptText = document.createElement('span');
            promptText.textContent = 'Sign in with your mobile number to check personalized eligibility.';
            const loginBtn = document.createElement('a');
            loginBtn.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
            loginBtn.className = 'btn btn-primary btn-sm';
            loginBtn.textContent = 'Sign In Now';
            loginPrompt.appendChild(promptText);
            loginPrompt.appendChild(loginBtn);
            eligCard.appendChild(loginPrompt);
        } else {
            // User Inputs Form (if scheme requires dynamic extra inputs)
            const inputsForm = document.createElement('form');
            inputsForm.id = 'eligibilityExtraInputsForm';
            inputsForm.className = 'extra-inputs-form mb-4';

            const rawUserInputs = scheme.user_inputs || [];
            const objectUserInputs = rawUserInputs.filter(u => typeof u === 'object' && u !== null && u.field);
            if (objectUserInputs.length > 0) {
                const inputsTitle = document.createElement('h4');
                inputsTitle.className = 'mb-2';
                inputsTitle.textContent = 'Additional Application Declarations';
                inputsForm.appendChild(inputsTitle);

                objectUserInputs.forEach(u => {
                    const fieldName = u.field;
                    const fieldType = u.type || (fieldName.includes('count') ? 'integer' : 'string');

                    const group = document.createElement('div');
                    group.className = 'form-group mb-3';

                    const promptText = u.prompt_key ? t(u.prompt_key) : '';
                    const labelText = (promptText && promptText !== u.prompt_key ? promptText : '') || u.label || fieldName.replace(/_/g, ' ').toUpperCase();

                    const label = document.createElement('label');
                    label.textContent = labelText + ' *';
                    group.appendChild(label);

                    if (fieldType === 'boolean') {
                        const checkWrap = document.createElement('div');
                        checkWrap.className = 'form-check';
                        const check = document.createElement('input');
                        check.type = 'checkbox';
                        check.className = 'form-check-input';
                        check.id = `input_${fieldName}`;
                        check.name = fieldName;
                        const checkLabel = document.createElement('label');
                        checkLabel.className = 'form-check-label';
                        checkLabel.setAttribute('for', `input_${fieldName}`);
                        checkLabel.textContent = `Confirm declaration for ${labelText}`;
                        checkWrap.appendChild(check);
                        checkWrap.appendChild(checkLabel);
                        group.appendChild(checkWrap);
                    } else {
                        const input = document.createElement('input');
                        input.type = fieldType === 'integer' ? 'number' : 'text';
                        input.className = 'form-input';
                        input.id = `input_${fieldName}`;
                        input.name = fieldName;
                        input.required = true;
                        if (fieldType === 'integer') {
                            input.min = String(u.min ?? 0);
                            if (u.max != null) input.max = String(u.max);
                            input.placeholder = 'e.g. 1';
                        } else {
                            if (u.min_length != null) input.minLength = u.min_length;
                            if (u.max_length != null) input.maxLength = u.max_length;
                            input.placeholder = `Enter ${labelText}`;
                        }
                        group.appendChild(input);
                    }

                    inputsForm.appendChild(group);
                });
            }

            const checkBtn = document.createElement('button');
            checkBtn.type = 'button';
            checkBtn.id = 'checkEligibilityBtn';
            checkBtn.className = 'btn btn-primary btn-lg';
            checkBtn.textContent = '⚡ Check My Eligibility Now';
            inputsForm.appendChild(checkBtn);

            eligCard.appendChild(inputsForm);

            // Container for rendered results
            const resultBox = document.createElement('div');
            resultBox.id = 'eligibilityResultContainer';
            resultBox.className = 'eligibility-result-box mt-4';
            eligCard.appendChild(resultBox);

            checkBtn.addEventListener('click', () => runEligibilityCheck(inputsForm, resultBox, checkBtn));
        }

        detailContainer.appendChild(eligCard);
    }

    async function runEligibilityCheck(inputsForm, resultBox, checkBtn) {
        checkBtn.disabled = true;
        checkBtn.textContent = 'Evaluating Eligibility Rules...';
        showLoading(resultBox, 'Running automated rule engine evaluation...');

        // Collect extra inputs
        const extraInputs = {};
        const formData = new FormData(inputsForm);
        formData.forEach((val, key) => {
            if (val === 'on') {
                extraInputs[key] = true;
            } else if (!isNaN(Number(val)) && val.trim() !== '') {
                extraInputs[key] = Number(val);
            } else {
                extraInputs[key] = val;
            }
        });

        // Resolve domain endpoint
        const domain = scheme.domain || 'welfare';
        let endpoint = '/api/v1/welfare/check';
        if (domain === 'scholarship') {
            endpoint = '/api/v1/scholarships/check';
        } else if (domain === 'shop') {
            endpoint = '/api/v1/shops/check';
        }

        try {
            const result = await apiFetch(endpoint, {
                method: 'POST',
                body: {
                    citizen_id: session.citizen_id,
                    scheme_code: scheme.code,
                    extra_inputs: extraInputs,
                },
            });
            hideLoading(resultBox);
            renderEligibilityResult(result, resultBox);
        } catch (err) {
            hideLoading(resultBox);

            // Check if 403 Consent Required
            if (err.status === 403 && (err.message.includes('Consent') || err.message.includes('consent'))) {
                const reqDocsStr = (scheme.required_docs || []).join(', ');
                const granted = await showConfirm(
                    'Vault Document Access Consent',
                    `To deterministically evaluate your eligibility for ${scheme.name}, do you authorize JANASEVA AI to access and verify your vault certificates (${reqDocsStr}) for '${domain}' application purposes?`,
                    { confirmText: 'I Authorize Verification', cancelText: 'Cancel' }
                );

                if (granted) {
                    try {
                        await apiFetch(`/api/v1/citizens/${session.citizen_id}/consent`, {
                            method: 'POST',
                            body: { purpose: domain },
                        });
                        showToast('Consent recorded! Re-evaluating criteria...', 'success');
                        await runEligibilityCheck(inputsForm, resultBox, checkBtn);
                        return;
                    } catch (consentErr) {
                        showToast(consentErr.message || 'Failed to record consent.', 'error');
                    }
                }
            } else {
                renderErrorPanel(resultBox, err, () => runEligibilityCheck(inputsForm, resultBox, checkBtn));
            }
        } finally {
            checkBtn.disabled = false;
            checkBtn.textContent = '⚡ Check My Eligibility Now';
        }
    }

    function renderEligibilityResult(res, container) {
        container.innerHTML = '';
        const panel = document.createElement('div');
        panel.className = 'evaluation-report card-box border';

        // Header: Status Badge + Title
        const header = document.createElement('div');
        header.className = 'eval-report-header d-flex justify-content-between align-items-center mb-3';

        const title = document.createElement('h4');
        title.className = 'mb-0';
        title.textContent = 'Eligibility Assessment Result';

        const badgeWrap = document.createElement('div');
        badgeWrap.innerHTML = renderStatusBadge(res.status);

        header.appendChild(title);
        header.appendChild(badgeWrap);
        panel.appendChild(header);

        // Explanation text
        const explanation = res.details?.explanation || res.recommendation || 'Evaluation complete.';
        const expBox = document.createElement('div');
        expBox.className = `alert ${res.passed ? 'alert-success' : 'alert-info'} mb-4`;
        expBox.textContent = explanation;
        panel.appendChild(expBox);

        // Per-Criterion Pass/Fail Breakdown
        const criteriaSection = document.createElement('div');
        criteriaSection.className = 'criteria-breakdown-section mb-4';

        const critTitle = document.createElement('h5');
        critTitle.textContent = 'Statutory Criteria Verification Breakdown:';
        criteriaSection.appendChild(critTitle);

        const criteriaList = document.createElement('div');
        criteriaList.className = 'criteria-list mt-2';

        const criteriaResults = res.details?.criteria_results || [];
        if (criteriaResults.length > 0) {
            criteriaResults.forEach(c => {
                const item = document.createElement('div');
                item.className = 'criterion-item d-flex justify-content-between align-items-center p-3 mb-2 border rounded';

                const left = document.createElement('div');
                const fieldName = document.createElement('strong');
                fieldName.textContent = (c.field || 'Criterion').replace(/_/g, ' ').toUpperCase();

                const metaSpan = document.createElement('div');
                metaSpan.className = 'small text-muted mt-1';
                const reqStr = formatCriterionExpected(c.expected, c.field);
                const actStr = formatCriterionActual(c.actual, c.field);
                const source = resolveCriterionSource(c, vaultDocuments);

                let metaText = `Requirement: ${reqStr} • Actual: ${actStr} • Source: ${source}`;
                if (!c.passed && c.reason) {
                    metaText += ` • Reason: ${c.reason}`;
                }
                metaSpan.textContent = metaText;

                left.appendChild(fieldName);
                left.appendChild(metaSpan);

                const right = document.createElement('div');
                const passBadge = document.createElement('span');
                if (c.passed) {
                    passBadge.className = 'badge bg-success text-white';
                    passBadge.textContent = '✓ Pass';
                } else {
                    passBadge.className = 'badge bg-danger text-white';
                    passBadge.textContent = '✕ Fail';
                }
                right.appendChild(passBadge);

                item.appendChild(left);
                item.appendChild(right);
                criteriaList.appendChild(item);
            });
        } else {
            // Fallback for passed_rules / failed_rules strings
            (res.passed_rules || []).forEach(rule => {
                const item = document.createElement('div');
                item.className = 'criterion-item d-flex justify-content-between p-2 mb-1 border rounded bg-success-subtle';
                const name = document.createElement('span');
                name.textContent = rule.replace(/_/g, ' ');
                const badge = document.createElement('span');
                badge.className = 'badge bg-success';
                badge.textContent = '✓ Passed';
                item.appendChild(name);
                item.appendChild(badge);
                criteriaList.appendChild(item);
            });
            (res.failed_rules || []).forEach(rule => {
                const item = document.createElement('div');
                item.className = 'criterion-item d-flex justify-content-between p-2 mb-1 border rounded bg-danger-subtle';
                const name = document.createElement('span');
                name.textContent = rule.replace(/_/g, ' ');
                const badge = document.createElement('span');
                badge.className = 'badge bg-danger';
                badge.textContent = '✕ Failed';
                item.appendChild(name);
                item.appendChild(badge);
                criteriaList.appendChild(item);
            });
        }

        criteriaSection.appendChild(criteriaList);
        panel.appendChild(criteriaSection);

        // Missing Documents Section
        const missingDocs = res.missing_docs || [];
        if (missingDocs.length > 0) {
            const missingSection = document.createElement('div');
            missingSection.className = 'missing-docs-panel alert alert-warning mb-4';

            const missHeader = document.createElement('strong');
            missHeader.className = 'd-block mb-2';
            missHeader.textContent = 'Missing Required Documents:';
            missingSection.appendChild(missHeader);

            missingDocs.forEach(docType => {
                const row = document.createElement('div');
                row.className = 'd-flex justify-content-between align-items-center mb-2';
                const docLabel = document.createElement('span');
                docLabel.textContent = `• ${docType.replace(/_/g, ' ').toUpperCase()} Certificate`;

                const uploadLink = document.createElement('a');
                uploadLink.href = '/documents';
                uploadLink.className = 'btn btn-sm btn-outline';
                uploadLink.textContent = 'Upload to Vault →';

                row.appendChild(docLabel);
                row.appendChild(uploadLink);
                missingSection.appendChild(row);
            });

            panel.appendChild(missingSection);
        }

        // Call to action button to apply
        const ctaWrap = document.createElement('div');
        ctaWrap.className = 'mt-4 pt-2 border-top d-flex gap-3';

        const applyBtn = document.createElement('a');
        applyBtn.href = `/apply/${encodeURIComponent(scheme.code)}`;
        applyBtn.className = 'btn btn-primary btn-lg';
        applyBtn.textContent = 'Proceed to Application &rarr;';
        ctaWrap.appendChild(applyBtn);

        panel.appendChild(ctaWrap);
        container.appendChild(panel);
    }

    window.addEventListener('languagechange', () => {
        if (scheme) {
            renderSchemeView();
        }
    });

    await loadSchemeData();
});
