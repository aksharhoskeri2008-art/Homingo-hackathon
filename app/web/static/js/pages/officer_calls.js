// JANASEVA AI - Officer Voice Calls & Transcripts Oversight
import { apiFetch, getSession } from '../api.js';
import { renderStatusBadge, formatDateTimeIST } from '../format.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';

let currentOffset = 0;
const PAGE_LIMIT = 15;
let totalCalls = 0;

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'officer') {
        window.location.href = '/officer/login';
        return;
    }

    const statusFilter = document.getElementById('callsStatusFilter');
    const citizenInput = document.getElementById('callsCitizenIdInput');
    const refreshBtn = document.getElementById('refreshCallsBtn');
    const prevBtn = document.getElementById('callsPrevBtn');
    const nextBtn = document.getElementById('callsNextBtn');
    const backBtn = document.getElementById('backToCallsListBtn');

    if (statusFilter) {
        statusFilter.addEventListener('change', () => {
            currentOffset = 0;
            loadCallsList();
        });
    }

    if (citizenInput) {
        citizenInput.addEventListener('change', () => {
            currentOffset = 0;
            loadCallsList();
        });
    }

    if (refreshBtn) {
        refreshBtn.addEventListener('click', () => loadCallsList());
    }

    if (prevBtn) {
        prevBtn.addEventListener('click', () => {
            if (currentOffset >= PAGE_LIMIT) {
                currentOffset -= PAGE_LIMIT;
                loadCallsList();
            }
        });
    }

    if (nextBtn) {
        nextBtn.addEventListener('click', () => {
            if (currentOffset + PAGE_LIMIT < totalCalls) {
                currentOffset += PAGE_LIMIT;
                loadCallsList();
            }
        });
    }

    if (backBtn) {
        backBtn.addEventListener('click', () => {
            const detailView = document.getElementById('callDetailView');
            const listView = document.getElementById('callsListView');
            if (detailView) detailView.style.display = 'none';
            if (listView) listView.style.display = 'block';
        });
    }

    await loadCallsList();
});

async function loadCallsList() {
    const container = document.getElementById('officerCallsList');
    const statusFilter = document.getElementById('callsStatusFilter');
    const citizenInput = document.getElementById('callsCitizenIdInput');
    const paginationInfo = document.getElementById('callsPaginationInfo');
    const prevBtn = document.getElementById('callsPrevBtn');
    const nextBtn = document.getElementById('callsNextBtn');

    if (!container) return;
    showLoading(container, 'Loading voice assistance sessions...');

    let url = `/api/v1/officer/calls?limit=${PAGE_LIMIT}&offset=${currentOffset}`;
    if (statusFilter && statusFilter.value) {
        url += `&status=${encodeURIComponent(statusFilter.value)}`;
    }
    if (citizenInput && citizenInput.value.trim()) {
        url += `&citizen_id=${encodeURIComponent(citizenInput.value.trim())}`;
    }

    try {
        const data = await apiFetch(url, { role: 'officer' });
        hideLoading(container);
        container.innerHTML = '';

        const items = Array.isArray(data.items) ? data.items : [];
        totalCalls = typeof data.total === 'number' ? data.total : items.length;

        if (paginationInfo) {
            const start = totalCalls === 0 ? 0 : currentOffset + 1;
            const end = Math.min(currentOffset + items.length, totalCalls);
            paginationInfo.textContent = `Showing ${start} – ${end} of ${totalCalls} call sessions`;
        }

        if (prevBtn) prevBtn.disabled = currentOffset === 0;
        if (nextBtn) nextBtn.disabled = currentOffset + PAGE_LIMIT >= totalCalls;

        if (items.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'empty-state card-box p-4 text-center';
            empty.textContent = 'No voice call sessions found matching the filter criteria.';
            container.appendChild(empty);
            return;
        }

        items.forEach(c => {
            renderCallSummaryCard(container, c);
        });
    } catch (err) {
        renderErrorPanel(container, err, () => loadCallsList());
    }
}

function renderCallSummaryCard(container, c) {
    const card = document.createElement('div');
    card.className = 'call-session-card card-box p-3 border rounded bg-white';

    const headerRow = document.createElement('div');
    headerRow.className = 'd-flex justify-content-between align-items-center mb-2 flex-wrap gap-2';

    const leftMeta = document.createElement('div');
    const titleStrong = document.createElement('strong');
    titleStrong.style.fontSize = '1.05rem';
    titleStrong.textContent = `Session: ${c.id}`;

    const subMeta = document.createElement('span');
    subMeta.className = 'text-muted ms-2';
    subMeta.style.fontSize = '0.85rem';
    subMeta.textContent = `Citizen ID: #${c.citizen_id || 'Guest'} • Channel: ${(c.channel || 'VOICE').toUpperCase()}`;

    leftMeta.appendChild(titleStrong);
    leftMeta.appendChild(subMeta);

    const rightBadges = document.createElement('div');
    rightBadges.className = 'd-flex align-items-center gap-2';

    const langBadge = document.createElement('span');
    langBadge.className = 'badge badge-outline';
    langBadge.textContent = (c.lang || 'en').toUpperCase();

    const statusBadgeWrapper = document.createElement('div');
    statusBadgeWrapper.innerHTML = renderStatusBadge(c.status);

    rightBadges.appendChild(langBadge);
    rightBadges.appendChild(statusBadgeWrapper);

    headerRow.appendChild(leftMeta);
    headerRow.appendChild(rightBadges);
    card.appendChild(headerRow);

    // Summary & details row
    const detailsRow = document.createElement('div');
    detailsRow.className = 'd-flex justify-content-between align-items-center flex-wrap gap-2 pt-2 border-top';

    const leftDetails = document.createElement('div');
    leftDetails.style.fontSize = '0.86rem';

    const timeSpan = document.createElement('span');
    timeSpan.className = 'text-muted me-3';
    timeSpan.textContent = `Started: ${formatDateTimeIST(c.started_at)}`;

    const turnsSpan = document.createElement('span');
    turnsSpan.className = 'badge badge-secondary me-3';
    turnsSpan.textContent = `${c.turn_count ?? 0} Conversation Turns`;

    leftDetails.appendChild(timeSpan);
    leftDetails.appendChild(turnsSpan);

    if (c.summary) {
        let summaryText = '';
        if (typeof c.summary === 'string') summaryText = c.summary;
        else if (c.summary.summary) summaryText = c.summary.summary;
        else if (c.summary.intent) summaryText = `Intent: ${c.summary.intent}`;

        if (summaryText) {
            const sumP = document.createElement('p');
            sumP.className = 'm-0 mt-1 text-muted text-truncate';
            sumP.style.maxWidth = '450px';
            sumP.textContent = `Summary: ${summaryText}`;
            leftDetails.appendChild(sumP);
        }
    }

    const viewBtn = document.createElement('button');
    viewBtn.type = 'button';
    viewBtn.className = 'btn btn-primary btn-sm';
    viewBtn.textContent = 'View Transcript & Summary →';
    viewBtn.addEventListener('click', () => loadCallDetail(c.id));

    detailsRow.appendChild(leftDetails);
    detailsRow.appendChild(viewBtn);
    card.appendChild(detailsRow);

    container.appendChild(card);
}

// ---------------------------------------------------------------------------
// Call Detail View (Full Masked Transcript & Case Summary)
// ---------------------------------------------------------------------------

async function loadCallDetail(callId) {
    const listView = document.getElementById('callsListView');
    const detailView = document.getElementById('callDetailView');
    const content = document.getElementById('callDetailContent');

    if (!content) return;

    if (listView) listView.style.display = 'none';
    if (detailView) detailView.style.display = 'block';

    showLoading(content, 'Loading conversation turns and case summary...');

    try {
        const sessionDetail = await apiFetch(`/api/v1/officer/calls/${encodeURIComponent(callId)}`, { role: 'officer' });
        hideLoading(content);
        content.innerHTML = '';
        renderCallDetail(content, sessionDetail);
    } catch (err) {
        renderErrorPanel(content, err, () => loadCallDetail(callId));
    }
}

function renderCallDetail(container, s) {
    // 1. Session Metadata Header Card
    const metaCard = document.createElement('div');
    metaCard.className = 'card-box p-4 mb-4';

    const headerTop = document.createElement('div');
    headerTop.className = 'd-flex justify-content-between align-items-center flex-wrap gap-2 mb-3';

    const leftMeta = document.createElement('div');
    const titleH2 = document.createElement('h2');
    titleH2.className = 'm-0';
    titleH2.style.fontSize = '1.3rem';
    titleH2.textContent = `Call Session: ${s.id}`;

    const subP = document.createElement('p');
    subP.className = 'text-muted m-0 mt-1';
    subP.style.fontSize = '0.9rem';
    subP.textContent = `Citizen ID: #${s.citizen_id || 'Guest'} • Channel: ${(s.channel || 'VOICE').toUpperCase()} • Language: ${(s.lang || 'en').toUpperCase()}`;

    leftMeta.appendChild(titleH2);
    leftMeta.appendChild(subP);

    const rightStatus = document.createElement('div');
    rightStatus.className = 'd-flex align-items-center gap-2';
    rightStatus.innerHTML = renderStatusBadge(s.status);

    headerTop.appendChild(leftMeta);
    headerTop.appendChild(rightStatus);
    metaCard.appendChild(headerTop);

    // Call timing info
    const timingRow = document.createElement('div');
    timingRow.className = 'd-flex gap-4 flex-wrap text-muted border-top pt-2';
    timingRow.style.fontSize = '0.85rem';

    const startSpan = document.createElement('span');
    startSpan.textContent = `Started: ${formatDateTimeIST(s.started_at)}`;
    const endSpan = document.createElement('span');
    endSpan.textContent = `Ended: ${formatDateTimeIST(s.ended_at)}`;
    const reasonSpan = document.createElement('span');
    reasonSpan.textContent = `End Reason: ${s.end_reason || 'Normal'}`;

    timingRow.appendChild(startSpan);
    timingRow.appendChild(endSpan);
    timingRow.appendChild(reasonSpan);
    metaCard.appendChild(timingRow);

    container.appendChild(metaCard);

    // 2. Case Summary Card (if generated)
    const summaryCard = document.createElement('div');
    summaryCard.className = 'card-box p-4 mb-4 border-info';
    summaryCard.style.borderLeft = '6px solid #0284c7';

    const sumH3 = document.createElement('h3');
    sumH3.style.fontSize = '1.15rem';
    sumH3.className = 'mb-2 text-primary';
    sumH3.textContent = 'Automatic AI Case Summary & Action Items';
    summaryCard.appendChild(sumH3);

    if (s.summary && Object.keys(s.summary).length > 0) {
        if (typeof s.summary === 'string') {
            const p = document.createElement('p');
            p.className = 'm-0';
            p.textContent = s.summary;
            summaryCard.appendChild(p);
        } else {
            // Dict summary
            if (s.summary.intent) {
                const intentP = document.createElement('p');
                intentP.className = 'mb-2';
                intentP.innerHTML = `<strong>Citizen Intent:</strong> `;
                intentP.appendChild(document.createTextNode(s.summary.intent));
                summaryCard.appendChild(intentP);
            }
            if (s.summary.summary) {
                const sumTextP = document.createElement('p');
                sumTextP.className = 'mb-2';
                sumTextP.innerHTML = `<strong>Overview:</strong> `;
                sumTextP.appendChild(document.createTextNode(s.summary.summary));
                summaryCard.appendChild(sumTextP);
            }
            if (Array.isArray(s.summary.action_items) && s.summary.action_items.length > 0) {
                const actTitle = document.createElement('strong');
                actTitle.className = 'd-block mb-1';
                actTitle.textContent = 'Identified Action Items:';
                summaryCard.appendChild(actTitle);

                const ul = document.createElement('ul');
                ul.className = 'm-0 ps-3';
                s.summary.action_items.forEach(item => {
                    const li = document.createElement('li');
                    li.textContent = item;
                    ul.appendChild(li);
                });
                summaryCard.appendChild(ul);
            }
        }
    } else {
        const noSum = document.createElement('p');
        noSum.className = 'text-muted m-0';
        noSum.textContent = `Summary status: ${s.summary_status || 'PENDING'}. No automated summary generated yet.`;
        summaryCard.appendChild(noSum);
    }
    container.appendChild(summaryCard);

    // 3. Conversation Turns & Masked Transcript
    const transcriptCard = document.createElement('div');
    transcriptCard.className = 'card-box p-4 mb-4';

    const transH3 = document.createElement('h3');
    transH3.style.fontSize = '1.15rem';
    transH3.className = 'mb-3';
    transH3.textContent = `Full Conversation Transcript (${(s.turns || []).length} turns)`;
    transcriptCard.appendChild(transH3);

    const turnsList = document.createElement('div');
    turnsList.className = 'd-flex flex-column gap-3';

    const turns = Array.isArray(s.turns) ? s.turns : [];
    if (turns.length === 0) {
        const noTurns = document.createElement('p');
        noTurns.className = 'text-muted m-0';
        noTurns.textContent = 'No conversation turns recorded for this session.';
        turnsList.appendChild(noTurns);
    } else {
        turns.forEach(t => {
            const isUser = t.role === 'citizen' || t.role === 'user';
            const turnBox = document.createElement('div');
            turnBox.className = `p-3 rounded border ${isUser ? 'bg-light border-primary' : 'bg-white border-secondary'}`;
            turnBox.style.maxWidth = '85%';
            if (isUser) {
                turnBox.style.alignSelf = 'flex-start';
                turnBox.style.borderLeft = '4px solid #2563eb';
            } else {
                turnBox.style.alignSelf = 'flex-end';
                turnBox.style.borderLeft = '4px solid #16a34a';
            }

            const turnHeader = document.createElement('div');
            turnHeader.className = 'd-flex justify-content-between align-items-center mb-1';

            const roleBadge = document.createElement('span');
            roleBadge.className = `badge ${isUser ? 'badge-primary' : 'badge-success'}`;
            roleBadge.textContent = isUser ? '👤 CITIZEN' : '🤖 ASSISTANT';

            const timeSmall = document.createElement('small');
            timeSmall.className = 'text-muted';
            timeSmall.textContent = formatDateTimeIST(t.ts);

            turnHeader.appendChild(roleBadge);
            turnHeader.appendChild(timeSmall);
            turnBox.appendChild(turnHeader);

            const textP = document.createElement('p');
            textP.className = 'm-0 mt-2';
            textP.style.fontSize = '0.92rem';
            textP.style.lineHeight = '1.5';
            textP.textContent = t.text || '';
            turnBox.appendChild(textP);

            if (t.application_ref) {
                const appRefBadge = document.createElement('div');
                appRefBadge.className = 'mt-2';
                const a = document.createElement('a');
                a.href = `/officer/applications/${encodeURIComponent(t.application_ref)}`;
                a.className = 'btn btn-outline btn-sm';
                a.textContent = `View Application (${t.application_ref})`;
                appRefBadge.appendChild(a);
                turnBox.appendChild(appRefBadge);
            }

            turnsList.appendChild(turnBox);
        });
    }

    transcriptCard.appendChild(turnsList);
    container.appendChild(transcriptCard);
}
