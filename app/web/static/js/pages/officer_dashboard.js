// JANASEVA AI - Officer Dashboard Overview
import { apiFetch, getSession } from '../api.js';
import { renderStatusBadge, formatDateIST } from '../format.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';

function formatDurationSeconds(sec) {
    if (sec === null || sec === undefined || isNaN(sec)) return '—';
    const num = Number(sec);
    if (num <= 0) return '0.0s';
    if (num < 60) return `${num.toFixed(1)}s`;
    const mins = Math.floor(num / 60);
    const remainingSecs = Math.round(num % 60);
    return `${mins}m ${remainingSecs}s`;
}

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'officer') {
        window.location.href = '/officer/login';
        return;
    }

    await Promise.allSettled([
        loadOfficerStats(),
        loadRecentQueue(),
    ]);
});

async function loadOfficerStats() {
    try {
        const stats = await apiFetch('/api/v1/officer/stats', { role: 'officer' });
        if (!stats) return;

        const counts = stats.status_counts || {};

        const totalEl = document.getElementById('statTotalApps');
        if (totalEl) totalEl.textContent = String(stats.total_applications ?? 0);

        const reviewEl = document.getElementById('statOfficerReview');
        if (reviewEl) reviewEl.textContent = String(counts.OFFICER_REVIEW ?? 0);

        const missingEl = document.getElementById('statMissingDocs');
        if (missingEl) missingEl.textContent = String(counts.MISSING_DOCS ?? 0);

        const approvedEl = document.getElementById('statApproved');
        if (approvedEl) {
            const manualApproved = counts.APPROVED ?? 0;
            const autoApproved = counts.AUTO_APPROVED ?? 0;
            approvedEl.textContent = String(manualApproved + autoApproved);
        }

        const autoSubEl = document.getElementById('statAutoApprovedSub');
        if (autoSubEl) {
            const autoCount = counts.AUTO_APPROVED ?? 0;
            const rejectedCount = counts.REJECTED ?? 0;
            autoSubEl.textContent = `${autoCount} auto-approved • ${rejectedCount} rejected`;
        }

        const autoRateEl = document.getElementById('statAutoRate');
        if (autoRateEl) {
            autoRateEl.textContent = `${(stats.percent_auto_approved ?? 0).toFixed(1)}%`;
        }

        // Show manual and auto processing times separately (no invented numbers)
        const autoProcTimeEl = document.getElementById('statAutoProcTime');
        if (autoProcTimeEl) {
            autoProcTimeEl.textContent = formatDurationSeconds(stats.auto_approved_avg_seconds);
        }

        const manualProcTimeEl = document.getElementById('statManualProcTime');
        if (manualProcTimeEl) {
            manualProcTimeEl.textContent = formatDurationSeconds(stats.avg_processing_time_seconds);
        }

        const healthAptsEl = document.getElementById('statHealthApts');
        if (healthAptsEl) {
            const apts = stats.appointment_counts || {};
            healthAptsEl.textContent = `${apts.BOOKED ?? 0} booked (${apts.total ?? 0} total)`;
        }
    } catch {
        // If stats fails, keep defaults without breaking page
    }
}

async function loadRecentQueue() {
    const container = document.getElementById('officerRecentQueue');
    if (!container) return;

    showLoading(container, 'Loading pending applications...');
    try {
        const queue = await apiFetch('/api/v1/officer/queue?limit=5', { role: 'officer' });
        hideLoading(container);
        container.innerHTML = '';

        const items = queue.items || [];
        if (items.length === 0) {
            const empty = document.createElement('p');
            empty.className = 'empty-state p-3 text-center';
            empty.textContent = 'No pending applications in queue! All clear.';
            container.appendChild(empty);
            return;
        }

        items.forEach(item => {
            const row = document.createElement('div');
            row.className = 'queue-item-row p-3 mb-2 border rounded bg-white d-flex justify-content-between align-items-center flex-wrap gap-2';

            const leftInfo = document.createElement('div');
            leftInfo.className = 'queue-item-meta';

            const refStrong = document.createElement('strong');
            refStrong.style.fontSize = '1.05rem';
            refStrong.style.display = 'block';
            refStrong.textContent = item.ref_no;

            const subMeta = document.createElement('span');
            subMeta.className = 'text-muted';
            subMeta.style.fontSize = '0.85rem';
            subMeta.textContent = `${(item.domain || '').toUpperCase()} • Submitted: ${formatDateIST(item.created_at)}`;

            leftInfo.appendChild(refStrong);
            leftInfo.appendChild(subMeta);

            const rightActions = document.createElement('div');
            rightActions.className = 'queue-item-actions d-flex align-items-center gap-2';

            const badgeWrap = document.createElement('div');
            badgeWrap.innerHTML = renderStatusBadge(item.status);

            const reviewBtn = document.createElement('a');
            reviewBtn.href = `/officer/applications/${encodeURIComponent(item.ref_no)}`;
            reviewBtn.className = 'btn-sm btn-primary';
            reviewBtn.textContent = 'Review Dossier →';

            rightActions.appendChild(badgeWrap);
            rightActions.appendChild(reviewBtn);

            row.appendChild(leftInfo);
            row.appendChild(rightActions);
            container.appendChild(row);
        });
    } catch (err) {
        renderErrorPanel(container, err, () => loadRecentQueue());
    }
}
