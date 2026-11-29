// JANASEVA AI - Officer Documents Review Page
import { apiFetch, getSession } from '../api.js';
import { renderStatusBadge, formatDateTimeIST } from '../format.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';

let activeDocForDecision = null;
let activeDocDecision = null; // 'approve' | 'reject'

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'officer') {
        window.location.href = '/officer/login';
        return;
    }

    const filter = document.getElementById('docStatusFilter');
    const refreshBtn = document.getElementById('refreshDocsBtn');

    if (filter) {
        filter.addEventListener('change', () => loadDocuments());
    }
    if (refreshBtn) {
        refreshBtn.addEventListener('click', () => loadDocuments());
    }

    setupModalControls(session);
    await loadDocuments();
});

async function loadDocuments() {
    const container = document.getElementById('officerDocsList');
    const filter = document.getElementById('docStatusFilter');
    if (!container) return;

    showLoading(container, 'Loading documents needing verification...');

    let url = '/api/v1/officer/documents?limit=50';
    if (filter && filter.value) {
        url += `&status=${encodeURIComponent(filter.value)}`;
    }

    try {
        const data = await apiFetch(url, { role: 'officer' });
        hideLoading(container);
        container.innerHTML = '';

        const docs = Array.isArray(data.items) ? data.items : [];
        if (docs.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'empty-state p-4 text-center card-box';
            empty.textContent = 'No documents found matching the selected status filter.';
            container.appendChild(empty);
            return;
        }

        docs.forEach(doc => {
            renderDocCard(container, doc);
        });
    } catch (err) {
        renderErrorPanel(container, err, () => loadDocuments());
    }
}

function renderDocCard(container, doc) {
    const card = document.createElement('div');
    card.className = 'officer-doc-item card-box p-3 border rounded bg-white';

    // Header Row
    const headerRow = document.createElement('div');
    headerRow.className = 'd-flex justify-content-between align-items-center mb-2 flex-wrap gap-2';

    const leftMeta = document.createElement('div');
    const docTitle = document.createElement('strong');
    docTitle.style.fontSize = '1.05rem';
    docTitle.textContent = `Document ID #${doc.id} • ${(doc.doc_type || 'DOCUMENT').toUpperCase()}`;

    const subMeta = document.createElement('span');
    subMeta.className = 'text-muted ms-2';
    subMeta.style.fontSize = '0.85rem';
    subMeta.textContent = `Citizen ID: #${doc.citizen_id}`;

    leftMeta.appendChild(docTitle);
    leftMeta.appendChild(subMeta);

    const rightStatus = document.createElement('div');
    rightStatus.className = 'd-flex align-items-center gap-2';

    const confBadge = document.createElement('span');
    confBadge.className = 'badge badge-secondary';
    confBadge.textContent = `OCR Confidence: ${typeof doc.confidence === 'number' ? (doc.confidence * 100).toFixed(0) : 'N/A'}%`;

    const statusBadgeWrapper = document.createElement('div');
    statusBadgeWrapper.innerHTML = renderStatusBadge(doc.status);

    rightStatus.appendChild(confBadge);
    rightStatus.appendChild(statusBadgeWrapper);

    headerRow.appendChild(leftMeta);
    headerRow.appendChild(rightStatus);
    card.appendChild(headerRow);

    // Warnings if present
    const warnings = Array.isArray(doc.warnings) ? doc.warnings : [];
    if (warnings.length > 0) {
        const warnBox = document.createElement('div');
        warnBox.className = 'mb-2';
        warnings.forEach(w => {
            const warnBadge = document.createElement('span');
            warnBadge.className = 'badge badge-warning me-1';
            warnBadge.textContent = `⚠️ Warning: ${w}`;
            warnBox.appendChild(warnBadge);
        });
        card.appendChild(warnBox);
    }

    // Internal flags if present
    const flags = doc.internal_flags || {};
    const flagKeys = Object.keys(flags);
    if (flagKeys.length > 0) {
        const flagBox = document.createElement('div');
        flagBox.className = 'mb-2';
        flagKeys.forEach(fk => {
            const flagBadge = document.createElement('span');
            flagBadge.className = 'badge badge-danger me-1';
            flagBadge.textContent = `🚩 Flag: ${fk}=${flags[fk]}`;
            flagBox.appendChild(flagBadge);
        });
        card.appendChild(flagBox);
    }

    // Extracted Fields (with Aadhaar masked)
    if (doc.extracted_data && Object.keys(doc.extracted_data).length > 0) {
        const fieldsGrid = document.createElement('div');
        fieldsGrid.className = 'extracted-fields-box p-2 bg-light border rounded mb-3 d-flex flex-wrap gap-3';
        fieldsGrid.style.fontSize = '0.82rem';

        Object.entries(doc.extracted_data).forEach(([k, v]) => {
            const item = document.createElement('div');
            const keySpan = document.createElement('span');
            keySpan.className = 'text-muted';
            keySpan.textContent = `${k.replace(/_/g, ' ')}: `;

            const valStrong = document.createElement('strong');
            let displayVal = String(v ?? '');
            if (k.toLowerCase().includes('aadhaar') || k.toLowerCase().includes('uid')) {
                // Mask Aadhaar e.g. XXXX-XXXX-1234
                const digits = displayVal.replace(/\D/g, '');
                if (digits.length >= 4) {
                    displayVal = `XXXX-XXXX-${digits.slice(-4)}`;
                }
            }
            valStrong.textContent = displayVal;

            item.appendChild(keySpan);
            item.appendChild(valStrong);
            fieldsGrid.appendChild(item);
        });

        card.appendChild(fieldsGrid);
    }

    // Actions Bar (Approve / Reject)
    const canDecide = doc.status === 'NEEDS_REVIEW' || doc.status === 'PENDING';
    const actionsRow = document.createElement('div');
    actionsRow.className = 'd-flex justify-content-between align-items-center pt-2 border-top flex-wrap gap-2';

    const timestampSpan = document.createElement('small');
    timestampSpan.className = 'text-muted';
    timestampSpan.textContent = `Uploaded: ${formatDateTimeIST(doc.created_at)}`;
    actionsRow.appendChild(timestampSpan);

    if (canDecide) {
        const btnsWrap = document.createElement('div');
        btnsWrap.className = 'd-flex gap-2';

        const approveBtn = document.createElement('button');
        approveBtn.type = 'button';
        approveBtn.className = 'btn btn-success btn-sm';
        approveBtn.textContent = '✓ Approve & Verify';
        approveBtn.addEventListener('click', () => openDocModal(doc, 'approve'));

        const rejectBtn = document.createElement('button');
        rejectBtn.type = 'button';
        rejectBtn.className = 'btn btn-danger btn-sm';
        rejectBtn.textContent = '✕ Reject';
        rejectBtn.addEventListener('click', () => openDocModal(doc, 'reject'));

        btnsWrap.appendChild(approveBtn);
        btnsWrap.appendChild(rejectBtn);
        actionsRow.appendChild(btnsWrap);
    } else {
        const finalBadge = document.createElement('span');
        finalBadge.className = 'text-muted';
        finalBadge.style.fontSize = '0.82rem';
        finalBadge.textContent = `Certificate decided (${doc.status}).`;
        actionsRow.appendChild(finalBadge);
    }

    card.appendChild(actionsRow);
    container.appendChild(card);
}

// ---------------------------------------------------------------------------
// Document Decision Modal
// ---------------------------------------------------------------------------

function openDocModal(doc, decision) {
    activeDocForDecision = doc;
    activeDocDecision = decision;

    const overlay = document.getElementById('docDecisionModalOverlay');
    const titleEl = document.getElementById('docModalTitle');
    const promptEl = document.getElementById('docModalPrompt');
    const remarksTag = document.getElementById('docRemarksRequiredTag');
    const remarksHelp = document.getElementById('docRemarksHelp');
    const submitBtn = document.getElementById('docModalSubmitBtn');
    const remarksInput = document.getElementById('docDecisionRemarks');
    const errorEl = document.getElementById('docModalError');

    if (errorEl) {
        errorEl.style.display = 'none';
        errorEl.textContent = '';
    }
    if (remarksInput) remarksInput.value = '';

    if (decision === 'approve') {
        if (titleEl) titleEl.textContent = 'Approve & Verify Certificate';
        if (promptEl) promptEl.textContent = `Confirm verification for ${doc.doc_type.toUpperCase()} (ID #${doc.id}) of Citizen #${doc.citizen_id}. This certificate will be marked VERIFIED in the citizen's vault.`;
        if (remarksTag) remarksTag.style.display = 'none';
        if (remarksHelp) remarksHelp.textContent = 'Remarks are optional for verification.';
        if (submitBtn) {
            submitBtn.textContent = 'Confirm Verification';
            submitBtn.className = 'btn btn-success';
        }
    } else {
        if (titleEl) titleEl.textContent = 'Reject Certificate';
        if (promptEl) promptEl.textContent = `Reject ${doc.doc_type.toUpperCase()} (ID #${doc.id}) of Citizen #${doc.citizen_id}. Remarks are mandatory so the citizen knows why the document was declined.`;
        if (remarksTag) remarksTag.style.display = 'inline';
        if (remarksHelp) remarksHelp.textContent = 'Remarks are mandatory when rejecting a document.';
        if (submitBtn) {
            submitBtn.textContent = 'Reject Document';
            submitBtn.className = 'btn btn-danger';
        }
    }

    if (overlay) overlay.style.display = 'flex';
}

function closeDocModal() {
    const overlay = document.getElementById('docDecisionModalOverlay');
    if (overlay) overlay.style.display = 'none';
    activeDocForDecision = null;
    activeDocDecision = null;
}

function setupModalControls(session) {
    const closeBtn = document.getElementById('docModalCloseBtn');
    const cancelBtn = document.getElementById('docModalCancelBtn');
    const submitBtn = document.getElementById('docModalSubmitBtn');

    if (closeBtn) closeBtn.addEventListener('click', closeDocModal);
    if (cancelBtn) cancelBtn.addEventListener('click', closeDocModal);

    if (submitBtn) {
        submitBtn.addEventListener('click', async () => {
            if (!activeDocForDecision || !activeDocDecision) return;

            const remarksInput = document.getElementById('docDecisionRemarks');
            const errorEl = document.getElementById('docModalError');
            const remarks = remarksInput ? remarksInput.value.trim() : '';

            if (activeDocDecision === 'reject' && !remarks) {
                if (errorEl) {
                    errorEl.textContent = 'Remarks are required when rejecting a document.';
                    errorEl.style.display = 'block';
                }
                return;
            }

            submitBtn.disabled = true;
            submitBtn.textContent = 'Submitting...';

            try {
                await apiFetch(`/api/v1/officer/documents/${activeDocForDecision.id}/decision`, {
                    method: 'POST',
                    role: 'officer',
                    body: {
                        decision: activeDocDecision,
                        remarks: remarks || (activeDocDecision === 'approve' ? 'Verified by officer' : ''),
                        officer_id: session.name || 'officer',
                    },
                });

                closeDocModal();
                loadDocuments();
            } catch (err) {
                submitBtn.disabled = false;
                submitBtn.textContent = 'Confirm';

                if (err.status === 409) {
                    alert('Document status was already updated by another officer.');
                    closeDocModal();
                    loadDocuments();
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
