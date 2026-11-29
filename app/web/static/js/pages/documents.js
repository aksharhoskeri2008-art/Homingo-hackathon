// JANASEVA AI - Citizen Documents Vault ("My Documents")
import { apiFetch, getSession } from '../api.js';
import { renderStatusBadge, formatDateTimeIST } from '../format.js';
import { renderErrorPanel, showLoading, hideLoading, showToast } from '../ui.js';

const CANONICAL_DOC_TYPES = [
    { type: 'aadhaar', name: 'Aadhaar Card', desc: 'Proof of Identity and Indian Citizenship' },
    { type: 'income', name: 'Income Certificate', desc: 'State Revenue Department Annual Household Income' },
    { type: 'caste', name: 'Caste / Community Certificate', desc: 'State Social Welfare Category Verification' },
    { type: 'domicile', name: 'Domicile Certificate', desc: 'Karnataka State Resident Proof' },
    { type: 'marksheet', name: 'Academic Marksheet', desc: 'Board / University Degree Transcript' },
    { type: 'shop_lease', name: 'Commercial Property Lease', desc: 'Registered Tenancy Agreement for Retail Trade' },
];

const MAX_FILE_SIZE = 5 * 1024 * 1024; // 5 MB
const ALLOWED_EXTENSIONS = ['.pdf', '.png', '.jpg', '.jpeg'];
const ALLOWED_MIMES = ['application/pdf', 'image/png', 'image/jpeg', 'image/jpg'];

function maskAadhaar(val) {
    if (!val) return '—';
    const clean = String(val).replace(/\s+/g, '').replace(/-/g, '');
    if (clean.length >= 8) {
        return 'XXXX-XXXX-' + clean.slice(-4);
    }
    return 'XXXX-' + clean.slice(-4);
}

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'citizen') {
        window.location.href = '/login?next=/documents';
        return;
    }

    const docList = document.getElementById('citizenVaultDocList');
    const uploadForm = document.getElementById('vaultUploadForm');
    const fileInput = document.getElementById('vaultFileInput');
    const docTypeSelect = document.getElementById('vaultDocTypeSelect');
    const clientError = document.getElementById('fileClientError');
    const uploadBtn = document.getElementById('vaultUploadBtn');

    function clearFileError() {
        if (clientError) clientError.textContent = '';
    }

    async function loadVault() {
        if (!docList) return;
        showLoading(docList, 'Loading your verified documents vault...');
        try {
            const vault = await apiFetch(`/api/v1/citizens/${session.citizen_id}/vault`);
            hideLoading(docList);
            docList.innerHTML = '';

            const vaultDocs = vault.documents || [];
            const docsByType = {};
            vaultDocs.forEach(d => {
                // If multiple, keep current/verified
                if (!docsByType[d.doc_type] || d.status === 'VERIFIED') {
                    docsByType[d.doc_type] = d;
                }
            });

            CANONICAL_DOC_TYPES.forEach(item => {
                const doc = docsByType[item.type];
                const card = document.createElement('div');
                card.className = 'vault-doc-card card-box mb-4 border';

                // Top Bar
                const top = document.createElement('div');
                top.className = 'd-flex justify-content-between align-items-center mb-2';

                const title = document.createElement('h4');
                title.className = 'mb-0';
                title.textContent = item.name;

                const badgeWrap = document.createElement('div');
                if (doc) {
                    badgeWrap.innerHTML = renderStatusBadge(doc.status);
                } else {
                    const unBadge = document.createElement('span');
                    unBadge.className = 'badge bg-secondary-subtle text-secondary border';
                    unBadge.textContent = '⚪ Not Uploaded';
                    badgeWrap.appendChild(unBadge);
                }

                top.appendChild(title);
                top.appendChild(badgeWrap);
                card.appendChild(top);

                // Subtitle
                const sub = document.createElement('p');
                sub.className = 'text-muted small mb-3';
                sub.textContent = item.desc;
                card.appendChild(sub);

                if (doc) {
                    // Meta row: Confidence & Verification timestamp
                    const metaRow = document.createElement('div');
                    metaRow.className = 'doc-meta-row d-flex flex-wrap gap-3 small text-muted mb-3 p-2 bg-light rounded';

                    const confSpan = document.createElement('span');
                    const pct = Math.round((doc.confidence || 0) * 100);
                    confSpan.textContent = `OCR Confidence: ${pct}%`;

                    const dateSpan = document.createElement('span');
                    dateSpan.textContent = `Verified: ${formatDateTimeIST(doc.verified_at || doc.created_at)}`;

                    const hashSpan = document.createElement('span');
                    hashSpan.textContent = `Fingerprint: ${(doc.doc_hash || '').slice(0, 10)}...`;

                    metaRow.appendChild(confSpan);
                    metaRow.appendChild(dateSpan);
                    metaRow.appendChild(hashSpan);
                    card.appendChild(metaRow);

                    // Explanation for NEEDS_REVIEW
                    if (doc.status === 'NEEDS_REVIEW') {
                        const reviewExp = document.createElement('div');
                        reviewExp.className = 'alert alert-warning mb-3';
                        const reviewStrong = document.createElement('strong');
                        reviewStrong.className = 'd-block mb-1';
                        reviewStrong.textContent = '⏳ Waiting for an officer:';
                        const reviewMsg = document.createElement('p');
                        reviewMsg.className = 'mb-0 small';
                        reviewMsg.textContent = 'Your certificate was securely received and flagged for manual scrutiny by a departmental verification officer. No action is required from you unless requested.';
                        reviewExp.appendChild(reviewStrong);
                        reviewExp.appendChild(reviewMsg);
                        card.appendChild(reviewExp);
                    }

                    // Warnings
                    const warnings = doc.warnings || [];
                    if (warnings.length > 0) {
                        const warnBox = document.createElement('div');
                        warnBox.className = 'alert alert-warning small p-2 mb-3';
                        const warnTitle = document.createElement('strong');
                        warnTitle.textContent = 'Quality & Consistency Notes:';
                        warnBox.appendChild(warnTitle);

                        const ul = document.createElement('ul');
                        ul.className = 'mb-0 mt-1 ps-3';
                        warnings.forEach(w => {
                            const li = document.createElement('li');
                            li.textContent = w;
                            ul.appendChild(li);
                        });
                        warnBox.appendChild(ul);
                        card.appendChild(warnBox);
                    }

                    // Extracted Fields Table
                    const fields = doc.extracted_data || doc.extracted_fields || {};
                    const fieldKeys = Object.keys(fields);
                    if (fieldKeys.length > 0) {
                        const fieldsWrap = document.createElement('div');
                        fieldsWrap.className = 'extracted-fields-box mb-3';

                        const fTitle = document.createElement('strong');
                        fTitle.className = 'd-block small text-muted mb-2';
                        fTitle.textContent = 'Extracted Digital Fields (Automated OCR):';
                        fieldsWrap.appendChild(fTitle);

                        const table = document.createElement('table');
                        table.className = 'table table-sm table-bordered small mb-0';
                        const tbody = document.createElement('tbody');

                        fieldKeys.forEach(k => {
                            const tr = document.createElement('tr');
                            const th = document.createElement('th');
                            th.className = 'bg-light w-25 text-muted';
                            th.textContent = k.replace(/_/g, ' ').toUpperCase();

                            const td = document.createElement('td');
                            let val = fields[k];

                            // Aadhaar masking
                            if (item.type === 'aadhaar' && (k.includes('aadhaar') || k.includes('number') || k.includes('uid') || /^\d{12}$/.test(String(val)))) {
                                td.textContent = maskAadhaar(val);
                            } else if (typeof val === 'number' && k.includes('income')) {
                                td.textContent = '₹' + Number(val).toLocaleString('en-IN');
                            } else if (typeof val === 'object' && val !== null) {
                                td.textContent = JSON.stringify(val);
                            } else {
                                td.textContent = String(val ?? '—');
                            }

                            tr.appendChild(th);
                            tr.appendChild(td);
                            tbody.appendChild(tr);
                        });

                        table.appendChild(tbody);
                        fieldsWrap.appendChild(table);
                        card.appendChild(fieldsWrap);
                    }

                    // Re-upload Button
                    const reuploadBtn = document.createElement('button');
                    reuploadBtn.type = 'button';
                    reuploadBtn.className = 'btn btn-sm btn-outline';
                    reuploadBtn.textContent = '🔄 Re-upload Certificate';
                    reuploadBtn.addEventListener('click', () => {
                        if (docTypeSelect) docTypeSelect.value = item.type;
                        if (fileInput) fileInput.click();
                        uploadForm?.scrollIntoView({ behavior: 'smooth' });
                    });
                    card.appendChild(reuploadBtn);
                } else {
                    // Upload prompt for unuploaded doc
                    const uploadPromptBtn = document.createElement('button');
                    uploadPromptBtn.type = 'button';
                    uploadPromptBtn.className = 'btn btn-sm btn-primary';
                    uploadPromptBtn.textContent = '+ Upload Certificate';
                    uploadPromptBtn.addEventListener('click', () => {
                        if (docTypeSelect) docTypeSelect.value = item.type;
                        if (fileInput) fileInput.click();
                        uploadForm?.scrollIntoView({ behavior: 'smooth' });
                    });
                    card.appendChild(uploadPromptBtn);
                }

                docList.appendChild(card);
            });
        } catch (err) {
            renderErrorPanel(docList, err, loadVault);
        }
    }

    // Client-side file validation and upload
    if (uploadForm) {
        uploadForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            clearFileError();

            const file = fileInput?.files?.[0];
            const docType = docTypeSelect?.value;

            if (!file) {
                if (clientError) clientError.textContent = 'Please select a document file to upload.';
                return;
            }

            // 1. Client check: File size (<= 5 MB)
            if (file.size > MAX_FILE_SIZE) {
                if (clientError) clientError.textContent = 'File size exceeds the 5 MB maximum limit (HTTP 413). Please choose a smaller file.';
                return;
            }

            if (file.size === 0) {
                if (clientError) clientError.textContent = 'Selected file is empty (0 bytes, HTTP 400). Please select a valid document.';
                return;
            }

            // 2. Client check: File extension and MIME type (PDF, PNG, JPEG)
            const fileName = file.name.toLowerCase();
            const hasValidExt = ALLOWED_EXTENSIONS.some(ext => fileName.endsWith(ext));
            const hasValidMime = ALLOWED_MIMES.includes(file.type.toLowerCase()) || file.type === '';

            if (!hasValidExt && !hasValidMime) {
                if (clientError) clientError.textContent = 'Unsupported file format (HTTP 415). Only PDF, PNG, and JPEG documents are permitted.';
                return;
            }

            const formData = new FormData();
            formData.append('citizen_id', session.citizen_id);
            formData.append('doc_type', docType);
            formData.append('file', file);

            uploadBtn.disabled = true;
            uploadBtn.textContent = 'Processing OCR & Verifying...';

            try {
                await apiFetch('/api/v1/documents/verify', {
                    method: 'POST',
                    formData,
                });
                showToast(`Certificate uploaded and processed successfully!`, 'success');
                uploadForm.reset();
                await loadVault();
            } catch (err) {
                if (err.status === 413) {
                    if (clientError) clientError.textContent = 'File size exceeds the 5 MB maximum limit allowed by the server.';
                } else if (err.status === 415 || (err.status === 400 && err.message.includes('type'))) {
                    if (clientError) clientError.textContent = 'Unsupported file type. Only PDF, PNG, and JPEG files are permitted.';
                } else if (err.status === 409) {
                    if (clientError) clientError.textContent = err.message || 'Concurrent upload conflict detected. Please try again.';
                } else {
                    if (clientError) clientError.textContent = err.message || 'Upload failed. Please check the document and try again.';
                }
            } finally {
                uploadBtn.disabled = false;
                uploadBtn.textContent = 'Upload & Verify Document →';
            }
        });
    }

    if (fileInput) {
        fileInput.addEventListener('change', () => {
            clearFileError();
            const file = fileInput.files?.[0];
            if (file) {
                if (file.size > MAX_FILE_SIZE) {
                    if (clientError) clientError.textContent = 'File size exceeds 5 MB. Please select a smaller file.';
                }
            }
        });
    }

    await loadVault();
});
