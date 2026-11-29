// JANASEVA AI - Officer Review Queue
import { apiFetch, getSession } from '../api.js';
import { renderStatusBadge, formatDateIST } from '../format.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';

let currentOffset = 0;
const PAGE_LIMIT = 15;
let totalItems = 0;

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'officer') {
        window.location.href = '/officer/login';
        return;
    }

    const statusFilter = document.getElementById('queueStatusFilter');
    const domainFilter = document.getElementById('queueDomainFilter');
    const sortFilter = document.getElementById('queueSortFilter');
    const refreshBtn = document.getElementById('queueRefreshBtn');
    const prevBtn = document.getElementById('queuePrevBtn');
    const nextBtn = document.getElementById('queueNextBtn');

    if (statusFilter) {
        statusFilter.addEventListener('change', () => {
            currentOffset = 0;
            loadQueue();
        });
    }

    if (domainFilter) {
        domainFilter.addEventListener('change', () => {
            currentOffset = 0;
            loadQueue();
        });
    }

    if (sortFilter) {
        sortFilter.addEventListener('change', () => {
            currentOffset = 0;
            loadQueue();
        });
    }

    if (refreshBtn) {
        refreshBtn.addEventListener('click', () => {
            loadQueue();
        });
    }

    if (prevBtn) {
        prevBtn.addEventListener('click', () => {
            if (currentOffset >= PAGE_LIMIT) {
                currentOffset -= PAGE_LIMIT;
                loadQueue();
            }
        });
    }

    if (nextBtn) {
        nextBtn.addEventListener('click', () => {
            if (currentOffset + PAGE_LIMIT < totalItems) {
                currentOffset += PAGE_LIMIT;
                loadQueue();
            }
        });
    }

    await loadQueue();
});

async function loadQueue() {
    const tableBody = document.getElementById('queueTableBody');
    const statusFilter = document.getElementById('queueStatusFilter');
    const domainFilter = document.getElementById('queueDomainFilter');
    const sortFilter = document.getElementById('queueSortFilter');
    const paginationInfo = document.getElementById('queuePaginationInfo');
    const prevBtn = document.getElementById('queuePrevBtn');
    const nextBtn = document.getElementById('queueNextBtn');

    if (!tableBody) return;
    showLoading(tableBody, 'Loading review queue...');

    let url = `/api/v1/officer/queue?limit=${PAGE_LIMIT}&offset=${currentOffset}`;

    if (statusFilter && statusFilter.value) {
        url += `&status=${encodeURIComponent(statusFilter.value)}`;
    }
    if (domainFilter && domainFilter.value) {
        url += `&domain=${encodeURIComponent(domainFilter.value)}`;
    }
    if (sortFilter && sortFilter.value) {
        url += `&sort=${encodeURIComponent(sortFilter.value)}`;
    }

    try {
        const data = await apiFetch(url, { role: 'officer' });
        hideLoading(tableBody);
        tableBody.innerHTML = '';

        const items = Array.isArray(data.items) ? data.items : [];
        totalItems = typeof data.total === 'number' ? data.total : items.length;

        // Update pagination UI
        if (paginationInfo) {
            const start = totalItems === 0 ? 0 : currentOffset + 1;
            const end = Math.min(currentOffset + items.length, totalItems);
            paginationInfo.textContent = `Showing ${start} – ${end} of ${totalItems} applications`;
        }

        if (prevBtn) {
            prevBtn.disabled = currentOffset === 0;
        }

        if (nextBtn) {
            nextBtn.disabled = currentOffset + PAGE_LIMIT >= totalItems;
        }

        if (items.length === 0) {
            const emptyTr = document.createElement('tr');
            const emptyTd = document.createElement('td');
            emptyTd.colSpan = 6;
            emptyTd.className = 'text-center py-4 text-muted';
            emptyTd.textContent = 'No applications found matching the selected filter criteria.';
            emptyTr.appendChild(emptyTd);
            tableBody.appendChild(emptyTr);
            return;
        }

        items.forEach(item => {
            const tr = document.createElement('tr');
            tr.style.borderBottom = '1px solid #e2e8f0';

            // Reference #
            const tdRef = document.createElement('td');
            tdRef.style.padding = '0.75rem 0.5rem';
            const refStrong = document.createElement('strong');
            refStrong.textContent = item.ref_no;
            tdRef.appendChild(refStrong);

            // Domain / Scheme
            const tdDomain = document.createElement('td');
            tdDomain.style.padding = '0.75rem 0.5rem';
            const domainSpan = document.createElement('span');
            domainSpan.className = 'badge badge-secondary me-1';
            domainSpan.textContent = (item.domain || '').toUpperCase();
            const schemeSmall = document.createElement('small');
            schemeSmall.className = 'text-muted d-block';
            schemeSmall.textContent = item.scheme_code || '';
            tdDomain.appendChild(domainSpan);
            tdDomain.appendChild(schemeSmall);

            // Submitted Time
            const tdTime = document.createElement('td');
            tdTime.style.padding = '0.75rem 0.5rem';
            tdTime.style.fontSize = '0.88rem';
            tdTime.textContent = formatDateIST(item.created_at);

            // Status Badge
            const tdStatus = document.createElement('td');
            tdStatus.style.padding = '0.75rem 0.5rem';
            tdStatus.innerHTML = renderStatusBadge(item.status);

            // Summary / Explanation
            const tdSummary = document.createElement('td');
            tdSummary.style.padding = '0.75rem 0.5rem';
            tdSummary.style.fontSize = '0.84rem';
            tdSummary.style.maxWidth = '280px';
            tdSummary.textContent = item.summary || 'Awaiting officer review.';

            // Action Review Link
            const tdAction = document.createElement('td');
            tdAction.style.padding = '0.75rem 0.5rem';
            tdAction.style.textAlign = 'right';
            const reviewBtn = document.createElement('a');
            reviewBtn.href = `/officer/applications/${encodeURIComponent(item.ref_no)}`;
            reviewBtn.className = 'btn-sm btn-primary';
            reviewBtn.textContent = 'Review Dossier →';
            tdAction.appendChild(reviewBtn);

            tr.appendChild(tdRef);
            tr.appendChild(tdDomain);
            tr.appendChild(tdTime);
            tr.appendChild(tdStatus);
            tr.appendChild(tdSummary);
            tr.appendChild(tdAction);

            tableBody.appendChild(tr);
        });
    } catch (err) {
        renderErrorPanel(tableBody, err, () => loadQueue());
    }
}
