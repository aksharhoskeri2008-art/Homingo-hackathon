// JANASEVA AI - Officer Application Review & Decision Detail
import { apiFetch, getSession } from '../api.js';
import {
    renderStatusBadge,
    formatDateTimeIST,
    formatDateIST,
    formatCriterionExpected,
    formatCriterionActual,
    resolveCriterionSource,
    formatDocType,
} from '../format.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';

let currentApp = null;
let currentAction = null; // 'approve' | 'reject' | 'request_docs'

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'officer') {
        window.location.href = '/officer/login';
        return;
    }

    const pathParts = window.location.pathname.split('/');
    const refNo = pathParts[pathParts.length - 1];
    if (!refNo) return;

    setupModalControls(session, refNo);
    await loadApplicationDetail(refNo);
});

async function loadApplicationDetail(refNo) {
    const container = document.getElementById('reviewDetailContainer');
    if (!container) return;

    showLoading(container, 'Loading application scrutiny dossier...');
    try {
        const app = await apiFetch(`/api/v1/officer/applications/${encodeURIComponent(refNo)}`, { role: 'officer' });
        hideLoading(container);
        currentApp = app;
        container.innerHTML = '';
        renderDossier(container, app);
    } catch (err) {
        if (err.status === 409) {
            handleConflictReload();
            return;
        }
        renderErrorPanel(container, err, () => loadApplicationDetail(refNo));
    }
}

function handleConflictReload() {
    const banner = document.getElementById('conflictAlertBanner');
    if (banner) {
        banner.style.display = 'block';
        banner.scrollIntoView({ behavior: 'smooth' });
    }
    setTimeout(() => {
        window.location.reload();
    }, 2000);
}

function renderDossier(container, app) {
    // 1. Dossier Header Card
    const headerCard = document.createElement('div');
    headerCard.className = 'card-box p-4 mb-4';

    const headerTop = document.createElement('div');
    headerTop.className = 'd-flex justify-content-between align-items-center flex-wrap gap-2 mb-3';

    const leftMeta = document.createElement('div');
    const titleH2 = document.createElement('h2');
    titleH2.className = 'm-0';
    titleH2.style.fontSize = '1.4rem';
    titleH2.textContent = `Dossier: ${app.ref_no}`;

    const subP = document.createElement('p');
    subP.className = 'text-muted m-0 mt-1';
    subP.style.fontSize = '0.9rem';
    subP.textContent = `Scheme: ${app.scheme_code} • Domain: ${(app.domain || '').toUpperCase()} • Citizen ID: #${app.citizen_id} • Filed: ${formatDateIST(app.created_at)}`;

    leftMeta.appendChild(titleH2);
    leftMeta.appendChild(subP);

    const rightStatus = document.createElement('div');
    rightStatus.className = 'd-flex align-items-center gap-2';
    rightStatus.innerHTML = renderStatusBadge(app.status);

    headerTop.appendChild(leftMeta);
    headerTop.appendChild(rightStatus);
    headerCard.appendChild(headerTop);

    // Channel & Voice Transcript Snippet (if available)
    if (app.channel || app.transcript_snippet) {
        const channelRow = document.createElement('div');
        channelRow.className = 'channel-meta-box p-2 bg-light border rounded mb-3 d-flex align-items-center gap-3 flex-wrap';

        const channelBadge = document.createElement('span');
        channelBadge.className = 'badge badge-info';
        channelBadge.textContent = `Submission Channel: ${(app.channel || 'API').toUpperCase()}`;
        channelRow.appendChild(channelBadge);

        if (app.transcript_snippet) {
            const transcriptSnippet = document.createElement('div');
            transcriptSnippet.style.fontSize = '0.86rem';
            transcriptSnippet.className = 'text-muted';
            transcriptSnippet.textContent = `Transcript Evidence: "${app.transcript_snippet}"`;
            channelRow.appendChild(transcriptSnippet);
        }

        headerCard.appendChild(channelRow);
    }

    // Action Buttons Row
    const isDecided = ['APPROVED', 'REJECTED', 'AUTO_APPROVED'].includes(app.status);
    const actionsRow = document.createElement('div');
    actionsRow.className = 'd-flex gap-2 flex-wrap pt-2 border-top';

    if (isDecided) {
        const decidedNotice = document.createElement('div');
        decidedNotice.className = 'alert-banner alert-secondary p-2 rounded';
        decidedNotice.style.fontSize = '0.88rem';
        decidedNotice.textContent = `Application is finalized in status: ${app.status}. No further officer decisions allowed.`;
        actionsRow.appendChild(decidedNotice);
    } else {
        const approveBtn = document.createElement('button');
        approveBtn.type = 'button';
        approveBtn.className = 'btn btn-success btn-sm';
        approveBtn.textContent = '✓ Approve Application';
        approveBtn.addEventListener('click', () => openActionModal('approve'));

        const rejectBtn = document.createElement('button');
        rejectBtn.type = 'button';
        rejectBtn.className = 'btn btn-danger btn-sm';
        rejectBtn.textContent = '✕ Reject Application';
        rejectBtn.addEventListener('click', () => openActionModal('reject'));

        const reqDocsBtn = document.createElement('button');
        reqDocsBtn.type = 'button';
        reqDocsBtn.className = 'btn btn-warning btn-sm';
        reqDocsBtn.textContent = '📑 Request More Documents';
        reqDocsBtn.addEventListener('click', () => openActionModal('request_docs'));

        actionsRow.appendChild(approveBtn);
        actionsRow.appendChild(rejectBtn);
        actionsRow.appendChild(reqDocsBtn);
    }

    headerCard.appendChild(actionsRow);
    container.appendChild(headerCard);

    // 2. Evaluation Criteria - Document Verified Criteria
    const docCriteriaCard = document.createElement('div');
    docCriteriaCard.className = 'card-box p-4 mb-4';

    const docH3 = document.createElement('h3');
    docH3.style.fontSize = '1.15rem';
    docH3.className = 'mb-2';
    docH3.textContent = '1. Vault Document-Verified Criteria';
    docCriteriaCard.appendChild(docH3);

    const docCriteria = Array.isArray(app.document_verified_criteria) && app.document_verified_criteria.length > 0
        ? app.document_verified_criteria
        : (app.rule_report?.criteria_results || []).filter(c => c.source !== 'self_declared');

    if (docCriteria.length === 0) {
        const noDocCrit = document.createElement('p');
        noDocCrit.className = 'text-muted m-0';
        noDocCrit.textContent = 'No document-verified criteria evaluated for this scheme.';
        docCriteriaCard.appendChild(noDocCrit);
    } else {
        const listDiv = document.createElement('div');
        listDiv.className = 'd-flex flex-column gap-3 mt-3';

        docCriteria.forEach(c => {
            const item = document.createElement('div');
            item.className = 'criterion-item p-3 border rounded bg-white';

            const topRow = document.createElement('div');
            topRow.className = 'd-flex justify-content-between align-items-center mb-2';

            const reasonStrong = document.createElement('strong');
            reasonStrong.style.fontSize = '0.95rem';
            reasonStrong.textContent = (c.field || 'Criterion').replace(/_/g, ' ').toUpperCase();

            const passBadge = document.createElement('span');
            passBadge.className = `badge ${c.passed ? 'badge-success' : 'badge-danger'}`;
            passBadge.textContent = c.passed ? '✓ PASSED' : '✕ FAILED';

            topRow.appendChild(reasonStrong);
            topRow.appendChild(passBadge);
            item.appendChild(topRow);

            const detailP = document.createElement('p');
            detailP.className = 'text-muted mb-2';
            detailP.style.fontSize = '0.85rem';
            const reqStr = formatCriterionExpected(c.expected, c.field);
            const actStr = formatCriterionActual(c.actual, c.field);
            let pText = `Requirement: ${reqStr} • Actual: ${actStr}`;
            if (c.reason) {
                pText += ` • Reason: ${c.reason}`;
            }
            detailP.textContent = pText;
            item.appendChild(detailP);

            // Source Document Details (type, confidence, warnings, internal flags)
            const srcDoc = c.source_document;
            if (srcDoc) {
                const docBox = document.createElement('div');
                docBox.className = 'source-doc-box p-2 bg-light border rounded mt-2';
                docBox.style.fontSize = '0.82rem';

                const docTitle = document.createElement('strong');
                docTitle.className = 'd-block mb-1';
                docTitle.textContent = `📄 Source Document: ${(srcDoc.doc_type || 'DOCUMENT').toUpperCase()} (ID #${srcDoc.id})`;
                docBox.appendChild(docTitle);

                const confSpan = document.createElement('span');
                confSpan.className = 'me-3';
                confSpan.textContent = `OCR Confidence: ${typeof srcDoc.confidence === 'number' ? (srcDoc.confidence * 100).toFixed(0) : 'N/A'}%`;
                docBox.appendChild(confSpan);

                // Warnings highlighted
                const warnings = Array.isArray(srcDoc.warnings) ? srcDoc.warnings : [];
                if (warnings.length > 0) {
                    const warnWrap = document.createElement('div');
                    warnWrap.className = 'mt-1';
                    warnings.forEach(w => {
                        const warnBadge = document.createElement('span');
                        warnBadge.className = 'badge badge-warning me-1';
                        warnBadge.textContent = `⚠️ Warning: ${w}`;
                        warnWrap.appendChild(warnBadge);
                    });
                    docBox.appendChild(warnWrap);
                }

                // Internal flags highlighted
                const flags = srcDoc.internal_flags || {};
                const flagKeys = Object.keys(flags);
                if (flagKeys.length > 0) {
                    const flagWrap = document.createElement('div');
                    flagWrap.className = 'mt-1';
                    flagKeys.forEach(fk => {
                        const flagBadge = document.createElement('span');
                        flagBadge.className = 'badge badge-danger me-1';
                        flagBadge.textContent = `🚩 Internal Flag: ${fk}=${flags[fk]}`;
                        flagWrap.appendChild(flagBadge);
                    });
                    docBox.appendChild(flagWrap);
                }

                item.appendChild(docBox);
            }

            listDiv.appendChild(item);
        });

        docCriteriaCard.appendChild(listDiv);
    }
    container.appendChild(docCriteriaCard);

    // 3. Self-Declared Fields Separated with "Verify Manually" Mark
    const selfDeclaredCard = document.createElement('div');
    selfDeclaredCard.className = 'card-box p-4 mb-4 border-warning';
    selfDeclaredCard.style.borderLeft = '6px solid #f59e0b';

    const selfH3 = document.createElement('h3');
    selfH3.style.fontSize = '1.15rem';
    selfH3.className = 'mb-1 text-warning';
    selfH3.textContent = '2. Self-Declared Declarations (Verify Manually)';
    selfDeclaredCard.appendChild(selfH3);

    const selfSubP = document.createElement('p');
    selfSubP.className = 'text-muted mb-3';
    selfSubP.style.fontSize = '0.85rem';
    selfSubP.textContent = 'These fields were declared directly by the applicant and require physical scrutiny or on-site verification before granting approval.';
    selfDeclaredCard.appendChild(selfSubP);

    const selfCriteria = Array.isArray(app.self_declared_criteria) && app.self_declared_criteria.length > 0
        ? app.self_declared_criteria
        : (app.rule_report?.criteria_results || []).filter(c => c.source === 'self_declared');

    if (selfCriteria.length === 0) {
        const noSelf = document.createElement('p');
        noSelf.className = 'text-muted m-0';
        noSelf.textContent = 'No self-declared fields in this application.';
        selfDeclaredCard.appendChild(noSelf);
    } else {
        const selfList = document.createElement('div');
        selfList.className = 'd-flex flex-column gap-3';

        selfCriteria.forEach(sc => {
            const item = document.createElement('div');
            item.className = 'p-3 border rounded bg-white';

            const row = document.createElement('div');
            row.className = 'd-flex justify-content-between align-items-center mb-1 flex-wrap gap-2';

            const fieldName = document.createElement('strong');
            fieldName.textContent = (sc.field || 'Criterion').replace(/_/g, ' ').toUpperCase();

            const verifyBadge = document.createElement('span');
            verifyBadge.className = 'badge badge-warning';
            verifyBadge.style.fontSize = '0.82rem';
            verifyBadge.textContent = '⚠️ Verify Manually (Officer Scrutiny Required)';

            row.appendChild(fieldName);
            row.appendChild(verifyBadge);
            item.appendChild(row);

            const valP = document.createElement('p');
            valP.className = 'm-0 text-muted';
            valP.style.fontSize = '0.85rem';
            const reqStr = formatCriterionExpected(sc.expected, sc.field);
            const actStr = formatCriterionActual(sc.actual, sc.field);
            let text = `Requirement: ${reqStr} • Declared Value: ${actStr} • Source: Self-declared • Rule Passed: ${sc.passed ? '✓ Yes' : '✕ No'}`;
            if (sc.reason) {
                text += ` • Reason: ${sc.reason}`;
            }
            valP.textContent = text;
            item.appendChild(valP);

            selfList.appendChild(item);
        });

        selfDeclaredCard.appendChild(selfList);
    }
    container.appendChild(selfDeclaredCard);

    // 4. Form Data Section
    if (app.form_data && Object.keys(app.form_data).length > 0) {
        const formCard = document.createElement('div');
        formCard.className = 'card-box p-4 mb-4';

        const formH3 = document.createElement('h3');
        formH3.style.fontSize = '1.15rem';
        formH3.className = 'mb-3';
        formH3.textContent = '3. Applicant Form Submission Data';
        formCard.appendChild(formH3);

        const formGrid = document.createElement('div');
        formGrid.className = 'd-grid gap-2';
        formGrid.style.gridTemplateColumns = 'repeat(auto-fit, minmax(220px, 1fr))';

        Object.entries(app.form_data).forEach(([k, v]) => {
            const entry = document.createElement('div');
            entry.className = 'p-2 bg-light border rounded';
            entry.style.fontSize = '0.85rem';

            const label = document.createElement('span');
            label.className = 'text-muted d-block';
            label.textContent = k.replace(/_/g, ' ');

            const value = document.createElement('strong');
            value.textContent = String(v);

            entry.appendChild(label);
            entry.appendChild(value);
            formGrid.appendChild(entry);
        });

        formCard.appendChild(formGrid);
        container.appendChild(formCard);
    }

    // 5. Audit Trail Timeline
    const auditCard = document.createElement('div');
    auditCard.className = 'card-box p-4 mb-4';

    const auditH3 = document.createElement('h3');
    auditH3.style.fontSize = '1.15rem';
    auditH3.className = 'mb-3';
    auditH3.textContent = '4. Verification Audit Trail';
    auditCard.appendChild(auditH3);

    const auditLogs = Array.isArray(app.audit_logs) ? app.audit_logs : [];
    if (auditLogs.length === 0) {
        const noAudit = document.createElement('p');
        noAudit.className = 'text-muted m-0';
        noAudit.textContent = 'No audit log entries recorded yet.';
        auditCard.appendChild(noAudit);
    } else {
        const timeline = document.createElement('div');
        timeline.className = 'audit-timeline d-flex flex-column gap-3';

        auditLogs.forEach(log => {
            const entry = document.createElement('div');
            entry.className = 'audit-entry p-3 border-left-4 bg-light border rounded';
            entry.style.borderLeft = '4px solid #2563eb';

            const top = document.createElement('div');
            top.className = 'd-flex justify-content-between align-items-center mb-1';

            const actionStrong = document.createElement('strong');
            actionStrong.textContent = (log.action || 'EVENT').replace(/_/g, ' ');

            const timeSpan = document.createElement('small');
            timeSpan.className = 'text-muted';
            timeSpan.textContent = formatDateTimeIST(log.created_at);

            top.appendChild(actionStrong);
            top.appendChild(timeSpan);
            entry.appendChild(top);

            const actorP = document.createElement('p');
            actorP.className = 'text-muted mb-1';
            actorP.style.fontSize = '0.84rem';
            actorP.textContent = `Actor: ${log.actor || 'System'}`;
            entry.appendChild(actorP);

            if (log.details && Object.keys(log.details).length > 0) {
                const detP = document.createElement('div');
                detP.className = 'mt-1 p-2 bg-white border rounded';
                detP.style.fontSize = '0.8rem';
                detP.style.fontFamily = 'monospace';
                detP.textContent = JSON.stringify(log.details, null, 2);
                entry.appendChild(detP);
            }

            timeline.appendChild(entry);
        });

        auditCard.appendChild(timeline);
    }
    container.appendChild(auditCard);
}

// ---------------------------------------------------------------------------
// Action Modals & Decision Handling
// ---------------------------------------------------------------------------

function openActionModal(action) {
    currentAction = action;
    const overlay = document.getElementById('officerActionModalOverlay');
    const titleEl = document.getElementById('officerModalTitle');
    const promptEl = document.getElementById('officerModalPrompt');
    const remarksGroup = document.getElementById('officerRemarksGroup');
    const reqDocsGroup = document.getElementById('officerRequestDocsGroup');
    const remarksInput = document.getElementById('officerRemarksInput');
    const reqMsgInput = document.getElementById('officerReqMessageInput');
    const remarksRequiredTag = document.getElementById('remarksRequiredTag');
    const errorEl = document.getElementById('officerModalError');
    const submitBtn = document.getElementById('officerModalSubmitBtn');

    if (errorEl) {
        errorEl.style.display = 'none';
        errorEl.textContent = '';
    }
    if (remarksInput) remarksInput.value = '';
    if (reqMsgInput) reqMsgInput.value = '';

    if (action === 'approve') {
        if (titleEl) titleEl.textContent = 'Confirm Application Approval';
        if (promptEl) promptEl.textContent = `Are you sure you want to approve application ${currentApp.ref_no}? This will grant statutory benefits/licence to the citizen.`;
        if (remarksGroup) remarksGroup.style.display = 'block';
        if (reqDocsGroup) reqDocsGroup.style.display = 'none';
        if (remarksRequiredTag) remarksRequiredTag.style.display = 'none';
        if (submitBtn) {
            submitBtn.textContent = 'Approve Application';
            submitBtn.className = 'btn btn-success';
        }
    } else if (action === 'reject') {
        if (titleEl) titleEl.textContent = 'Confirm Application Rejection';
        if (promptEl) promptEl.textContent = `Are you sure you want to reject application ${currentApp.ref_no}? Detailed reasons are mandatory.`;
        if (remarksGroup) remarksGroup.style.display = 'block';
        if (reqDocsGroup) reqDocsGroup.style.display = 'none';
        if (remarksRequiredTag) remarksRequiredTag.style.display = 'inline';
        if (submitBtn) {
            submitBtn.textContent = 'Reject Application';
            submitBtn.className = 'btn btn-danger';
        }
    } else if (action === 'request_docs') {
        if (titleEl) titleEl.textContent = 'Request Additional Missing Documents';
        if (promptEl) promptEl.textContent = `Select which documents are required for application ${currentApp.ref_no} to proceed.`;
        if (remarksGroup) remarksGroup.style.display = 'none';
        if (reqDocsGroup) reqDocsGroup.style.display = 'block';
        if (submitBtn) {
            submitBtn.textContent = 'Send Document Request';
            submitBtn.className = 'btn btn-warning';
        }
    }

    if (overlay) overlay.style.display = 'flex';
}

function closeActionModal() {
    const overlay = document.getElementById('officerActionModalOverlay');
    if (overlay) overlay.style.display = 'none';
    currentAction = null;
}

function setupModalControls(session, refNo) {
    const closeBtn = document.getElementById('officerModalCloseBtn');
    const cancelBtn = document.getElementById('officerModalCancelBtn');
    const submitBtn = document.getElementById('officerModalSubmitBtn');

    if (closeBtn) closeBtn.addEventListener('click', closeActionModal);
    if (cancelBtn) cancelBtn.addEventListener('click', closeActionModal);

    if (submitBtn) {
        submitBtn.addEventListener('click', async () => {
            const errorEl = document.getElementById('officerModalError');
            const remarksInput = document.getElementById('officerRemarksInput');
            const reqMsgInput = document.getElementById('officerReqMessageInput');
            const remarks = remarksInput ? remarksInput.value.trim() : '';

            if (currentAction === 'reject') {
                if (!remarks) {
                    if (errorEl) {
                        errorEl.textContent = 'Remarks are strictly required when rejecting an application.';
                        errorEl.style.display = 'block';
                    }
                    return;
                }
            }

            let checkedTypes = [];
            if (currentAction === 'request_docs') {
                const checkboxes = document.querySelectorAll('input[name="reqDocType"]:checked');
                checkedTypes = Array.from(checkboxes).map(cb => cb.value);
                if (checkedTypes.length === 0) {
                    if (errorEl) {
                        errorEl.textContent = 'Please select at least one document type to request.';
                        errorEl.style.display = 'block';
                    }
                    return;
                }
            }

            submitBtn.disabled = true;
            submitBtn.textContent = 'Submitting...';

            try {
                if (currentAction === 'approve' || currentAction === 'reject') {
                    await apiFetch(`/api/v1/officer/applications/${encodeURIComponent(refNo)}/decision`, {
                        method: 'POST',
                        role: 'officer',
                        body: {
                            action: currentAction.toUpperCase(),
                            decision: currentAction,
                            remarks: remarks || (currentAction === 'approve' ? 'Approved by officer' : ''),
                            officer_id: session.name || 'officer',
                        },
                    });
                } else if (currentAction === 'request_docs') {
                    const message = reqMsgInput && reqMsgInput.value.trim()
                        ? reqMsgInput.value.trim()
                        : `Please upload missing certificates: ${checkedTypes.join(', ')}.`;

                    await apiFetch(`/api/v1/officer/applications/${encodeURIComponent(refNo)}/request-documents`, {
                        method: 'POST',
                        role: 'officer',
                        body: {
                            doc_types: checkedTypes,
                            message: message,
                            officer_id: session.name || 'officer',
                        },
                    });
                }

                closeActionModal();
                window.location.reload();
            } catch (err) {
                submitBtn.disabled = false;
                submitBtn.textContent = 'Confirm Action';

                if (err.status === 409) {
                    closeActionModal();
                    handleConflictReload();
                    return;
                }

                if (errorEl) {
                    errorEl.textContent = err.message || 'Action failed.';
                    errorEl.style.display = 'block';
                }
            }
        });
    }
}
