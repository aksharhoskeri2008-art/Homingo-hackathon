// JANASEVA AI - Citizen Application Detail, Timeline & Re-evaluation
import { apiFetch, getSession } from '../api.js';
import { renderStatusBadge, formatDateTimeIST } from '../format.js';
import { getLanguage } from '../i18n.js';
import { renderErrorPanel, showLoading, hideLoading, showToast } from '../ui.js';

const STATUS_EXPLANATIONS = {
    AUTO_APPROVED: {
        en: 'Congratulations! Your application has been automatically approved based on verified criteria from your digital document vault.',
        hi: 'बधाई हो! आपके डिजिटल दस्तावेज़ वॉल्ट के सत्यापित मानदंडों के आधार पर आपका आवेदन स्वचालित रूप से स्वीकृत हो गया है।',
        kn: 'ಅಭಿನಂದನೆಗಳು! ನಿಮ್ಮ ಡಿಜಿಟಲ್ ದಾಖಲೆಗಳ ಖಜಾನೆಯ ಪರಿಶೀಲಿಸಿದ ಮಾನದಂಡಗಳ ಆಧಾರದ ಮೇಲೆ ನಿಮ್ಮ ಅರ್ಜಿಯು ಸ್ವಯಂಚಾಲಿತವಾಗಿ ಅನುಮೋದಿಸಲ್ಪಟ್ಟಿದೆ.',
    },
    APPROVED: {
        en: 'Your application has been reviewed and formally approved by the designated departmental verification officer.',
        hi: 'आपके आवेदन की नामित विभागीय सत्यापन अधिकारी द्वारा समीक्षा की गई है और औपचारिक रूप से स्वीकृत किया गया है।',
        kn: 'ನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ನಿಯೋಜಿತ ಇಲಾಖಾ ಪರಿಶೀಲನಾ ಅಧಿಕಾರಿಯು ಪರಿಶೀಲಿಸಿ ಔಪಚಾರಿಕವಾಗಿ ಅನುಮೋದಿಸಿದ್ದಾರೆ.',
    },
    OFFICER_REVIEW: {
        en: 'Your application is currently under departmental scrutiny by a verification officer. You will be notified as soon as a decision is recorded.',
        hi: 'आपका आवेदन वर्तमान में एक सत्यापन अधिकारी द्वारा विभागीय जांच के अधीन है। निर्णय दर्ज होते ही आपको सूचित किया जाएगा।',
        kn: 'ನಿಮ್ಮ ಅರ್ಜಿಯು ಪ್ರಸ್ತುತ ಪರಿಶೀಲನಾ ಅಧಿಕಾರಿಯ ಇಲಾಖಾ ಪರಿಶೀಲನೆಯಲ್ಲಿದೆ. ನಿರ್ಧಾರ ದಾಖಲಾದ ತಕ್ಷಣ ನಿಮಗೆ ತಿಳಿಸಲಾಗುವುದು.',
    },
    MISSING_DOCS: {
        en: 'Action Required: The verification officer has requested additional or updated documents to proceed with processing your application.',
        hi: 'कार्रवाई आवश्यक: सत्यापन अधिकारी ने आपके आवेदन पर कार्रवाई आगे बढ़ाने के लिए अतिरिक्त या अद्यतन दस्तावेज़ों का अनुरोध किया है।',
        kn: 'ಕ್ರಮ ಅಗತ್ಯವಿದೆ: ನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ಮುಂದುವರಿಸಲು ಪರಿಶೀಲನಾ ಅಧಿಕಾರಿಯು ಹೆಚ್ಚುವರಿ ಅಥವಾ ಅಪ್‌ಡೇಟ್ ಮಾಡಿದ ದಾಖಲೆಗಳನ್ನು ವಿನಂತಿಸಿದ್ದಾರೆ.',
    },
    REJECTED: {
        en: 'Your application was rejected. Please review the officer remarks and criteria breakdown below for more information.',
        hi: 'आपका आवेदन अस्वीकार कर दिया गया था। कृपया अधिक जानकारी के लिए नीचे दिए गए अधिकारी की टिप्पणियों और मानदंडों की समीक्षा करें।',
        kn: 'ನಿಮ್ಮ ಅರ್ಜಿಯನ್ನು ತಿರಸ್ಕರಿಸಲಾಗಿದೆ. ಹೆಚ್ಚಿನ ಮಾಹಿತಿಗಾಗಿ ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಅಧಿಕಾರಿಗಳ ಟಿಪ್ಪಣಿಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.',
    },
    SUBMITTED: {
        en: 'Application received and queued for automated evaluation.',
        hi: 'आवेदन प्राप्त हुआ और स्वचालित मूल्यांकन के लिए कतारबद्ध है।',
        kn: 'ಅರ್ಜಿ ಸ್ವೀಕರಿಸಲಾಗಿದೆ ಮತ್ತು ಸ್ವಯಂಚಾಲಿತ ಮೌಲ್ಯಮಾಪನಕ್ಕಾಗಿ ಕಾಯುತ್ತಿದೆ.',
    },
    DRAFT: {
        en: 'Draft application. Complete submission to begin processing.',
        hi: 'प्रारूप आवेदन। प्रसंस्करण शुरू करने के लिए जमा करना पूरा करें।',
        kn: 'ಕರಡು ಅರ್ಜಿ. ಪ್ರಕ್ರಿಯೆ ಪ್ರಾರಂಭಿಸಲು ಸಲ್ಲಿಕೆ ಪೂರ್ಣಗೊಳಿಸಿ.',
    },
};

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'citizen') {
        const nextUrl = encodeURIComponent(window.location.pathname);
        window.location.href = `/login?next=${nextUrl}`;
        return;
    }

    const container = document.getElementById('applicationDetailContainer');
    const pathParts = window.location.pathname.split('/');
    const refNo = decodeURIComponent(pathParts[pathParts.length - 1]);

    if (!refNo || !container) return;

    let appData = null;
    let pollTimer = null;

    function getExplanation(status) {
        const lang = getLanguage();
        const entry = STATUS_EXPLANATIONS[status] || STATUS_EXPLANATIONS.SUBMITTED;
        return entry[lang] || entry.en;
    }

    async function fetchApplicationData() {
        return await apiFetch(`/api/v1/applications/${encodeURIComponent(refNo)}`);
    }

    async function loadInitial() {
        showLoading(container, `Loading tracking dossier for ${refNo}...`);
        try {
            appData = await fetchApplicationData();
            hideLoading(container);
            renderApplicationDetail();

            // Start 15s polling
            if (!pollTimer) {
                pollTimer = setInterval(async () => {
                    try {
                        const updated = await fetchApplicationData();
                        if (updated.status !== appData.status || (updated.audit_logs?.length !== appData.audit_logs?.length)) {
                            appData = updated;
                            renderApplicationDetail();
                            showToast(`Status updated: ${updated.status}`, 'info');
                        }
                    } catch {
                        // ignore poll network glitch
                    }
                }, 15000);
            }
        } catch (err) {
            renderErrorPanel(container, err, loadInitial);
        }
    }

    function renderApplicationDetail() {
        container.innerHTML = '';

        // 1. Header Card
        const header = document.createElement('div');
        header.className = 'app-detail-header card-box mb-4';

        const topRow = document.createElement('div');
        topRow.className = 'd-flex justify-content-between align-items-center mb-2 flex-wrap gap-2';

        const refEl = document.createElement('h3');
        refEl.className = 'mb-0 font-monospace';
        refEl.textContent = appData.ref_no;

        const badgeWrap = document.createElement('div');
        badgeWrap.innerHTML = renderStatusBadge(appData.status);

        topRow.appendChild(refEl);
        topRow.appendChild(badgeWrap);
        header.appendChild(topRow);

        const metaRow = document.createElement('div');
        metaRow.className = 'd-flex flex-wrap gap-3 text-muted small mt-2';

        const schemeSpan = document.createElement('span');
        schemeSpan.textContent = `Scheme: ${appData.scheme_code}`;

        const domainSpan = document.createElement('span');
        domainSpan.textContent = `Domain: ${(appData.domain || 'Welfare').toUpperCase()}`;

        const dateSpan = document.createElement('span');
        dateSpan.textContent = `Submitted: ${formatDateTimeIST(appData.created_at)}`;

        metaRow.appendChild(schemeSpan);
        metaRow.appendChild(domainSpan);
        metaRow.appendChild(dateSpan);
        header.appendChild(metaRow);

        container.appendChild(header);

        // 2. Plain-language Status Explanation Banner
        const expBox = document.createElement('div');
        const isPositive = ['AUTO_APPROVED', 'APPROVED'].includes(appData.status);
        const isWarning = ['MISSING_DOCS', 'OFFICER_REVIEW'].includes(appData.status);
        const isDanger = appData.status === 'REJECTED';

        let alertClass = 'alert-info';
        if (isPositive) alertClass = 'alert-success';
        else if (isWarning) alertClass = 'alert-warning';
        else if (isDanger) alertClass = 'alert-danger';

        expBox.className = `alert ${alertClass} mb-4 p-3`;

        const expTitle = document.createElement('strong');
        expTitle.className = 'd-block mb-1';
        expTitle.textContent = `Current Stage: ${appData.status.replace(/_/g, ' ')}`;

        const expText = document.createElement('p');
        expText.className = 'mb-0';
        expText.textContent = getExplanation(appData.status);

        expBox.appendChild(expTitle);
        expBox.appendChild(expText);
        container.appendChild(expBox);

        // 3. "Documents Needed" Panel (Active when MISSING_DOCS)
        if (appData.status === 'MISSING_DOCS') {
            const missingPanel = document.createElement('div');
            missingPanel.className = 'card-box border border-warning mb-4 bg-warning-subtle';

            const mTitle = document.createElement('h4');
            mTitle.className = 'text-warning-emphasis mb-2';
            mTitle.textContent = '📑 Documents Needed to Complete Verification';
            missingPanel.appendChild(mTitle);

            const mDesc = document.createElement('p');
            mDesc.className = 'text-muted small mb-3';
            mDesc.textContent = 'Please upload the requested official certificates. Once uploaded, the application will automatically re-evaluate.';
            missingPanel.appendChild(mDesc);

            // Determine requested doc types
            let requestedTypes = [];
            for (const log of appData.audit_logs || []) {
                if (log.action === 'OFFICER_REQUEST_DOCS' && log.details?.requested_doc_types) {
                    requestedTypes = log.details.requested_doc_types;
                    break;
                }
            }
            if (requestedTypes.length === 0 && appData.rule_report?.missing_docs) {
                requestedTypes = appData.rule_report.missing_docs;
            }
            if (requestedTypes.length === 0) {
                requestedTypes = ['income', 'caste', 'marksheet', 'shop_lease'];
            }

            const uploadList = document.createElement('div');
            uploadList.className = 'missing-docs-upload-list';

            requestedTypes.forEach(docType => {
                const row = document.createElement('div');
                row.className = 'd-flex justify-content-between align-items-center p-3 mb-2 bg-white rounded border';

                const left = document.createElement('div');
                const docName = document.createElement('strong');
                docName.textContent = docType.replace(/_/g, ' ').toUpperCase() + ' Certificate';
                left.appendChild(docName);

                const right = document.createElement('div');
                right.className = 'd-flex gap-2 align-items-center';

                const fileIn = document.createElement('input');
                fileIn.type = 'file';
                fileIn.accept = '.pdf,.png,.jpg,.jpeg';
                fileIn.className = 'form-input form-input-sm';
                fileIn.style.maxWidth = '250px';

                const upBtn = document.createElement('button');
                upBtn.type = 'button';
                upBtn.className = 'btn btn-sm btn-primary';
                upBtn.textContent = 'Upload & Re-evaluate';

                upBtn.addEventListener('click', async () => {
                    const file = fileIn.files?.[0];
                    if (!file) {
                        showToast('Please select a file to upload.', 'warning');
                        return;
                    }
                    if (file.size > 5 * 1024 * 1024) {
                        showToast('File size exceeds 5 MB limit.', 'warning');
                        return;
                    }

                    upBtn.disabled = true;
                    upBtn.textContent = 'Uploading...';

                    try {
                        const form = new FormData();
                        form.append('citizen_id', session.citizen_id);
                        form.append('doc_type', docType);
                        form.append('file', file);

                        // 1. Upload to vault
                        await apiFetch('/api/v1/documents/verify', {
                            method: 'POST',
                            formData: form,
                        });

                        // 2. Call documents-added re-evaluation endpoint
                        upBtn.textContent = 'Re-checking application...';
                        const updatedApp = await apiFetch(`/api/v1/applications/${encodeURIComponent(refNo)}/documents-added`, {
                            method: 'POST',
                        });

                        showToast('Document uploaded and application re-evaluated!', 'success');
                        appData = updatedApp;
                        renderApplicationDetail();
                    } catch (uploadErr) {
                        showToast(uploadErr.message || 'Upload failed.', 'error');
                        upBtn.disabled = false;
                        upBtn.textContent = 'Upload & Re-evaluate';
                    }
                });

                right.appendChild(fileIn);
                right.appendChild(upBtn);
                row.appendChild(left);
                row.appendChild(right);
                uploadList.appendChild(row);
            });

            missingPanel.appendChild(uploadList);
            container.appendChild(missingPanel);
        }

        // 4. Status History & Audit Timeline
        const timelineBox = document.createElement('div');
        timelineBox.className = 'card-box mb-4';

        const tTitle = document.createElement('h4');
        tTitle.className = 'mb-3';
        tTitle.textContent = 'Application History & Audit Trail';
        timelineBox.appendChild(tTitle);

        const logs = appData.audit_logs || [];
        if (logs.length === 0) {
            const noLogs = document.createElement('p');
            noLogs.className = 'text-muted small mb-0';
            noLogs.textContent = 'No audit log entries recorded yet.';
            timelineBox.appendChild(noLogs);
        } else {
            const list = document.createElement('div');
            list.className = 'audit-timeline-list';

            logs.forEach(log => {
                const item = document.createElement('div');
                item.className = 'timeline-entry p-3 mb-2 border-start border-3 border-primary bg-light rounded';

                const timeHeader = document.createElement('div');
                timeHeader.className = 'd-flex justify-content-between text-muted small mb-1';

                const actionSpan = document.createElement('strong');
                actionSpan.className = 'text-dark';
                actionSpan.textContent = log.action.replace(/_/g, ' ');

                const timeSpan = document.createElement('span');
                timeSpan.textContent = formatDateTimeIST(log.created_at);

                timeHeader.appendChild(actionSpan);
                timeHeader.appendChild(timeSpan);
                item.appendChild(timeHeader);

                const actorInfo = document.createElement('div');
                actorInfo.className = 'small text-muted';
                actorInfo.textContent = `Recorded by: ${log.actor}`;
                item.appendChild(actorInfo);

                if (log.details && Object.keys(log.details).length > 0) {
                    const remarks = log.details.remarks || log.details.message || log.details.explanation;
                    if (remarks) {
                        const remP = document.createElement('p');
                        remP.className = 'mb-0 mt-1 small fst-italic';
                        remP.textContent = `Remarks: "${remarks}"`;
                        item.appendChild(remP);
                    }
                }

                list.appendChild(item);
            });

            timelineBox.appendChild(list);
        }

        container.appendChild(timelineBox);

        // Back link
        const backWrap = document.createElement('div');
        const backLink = document.createElement('a');
        backLink.href = '/applications';
        backLink.className = 'btn btn-outline';
        backLink.textContent = '← Back to Applications List';
        backWrap.appendChild(backLink);
        container.appendChild(backWrap);
    }

    await loadInitial();
});
