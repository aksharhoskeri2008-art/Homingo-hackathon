// JANASEVA AI - Citizen Track Applications List (Paginated)
import { apiFetch, getSession } from '../api.js';
import { renderStatusBadge, formatDateTimeIST } from '../format.js';
import { getLanguage } from '../i18n.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'citizen') {
        window.location.href = '/login?next=/applications';
        return;
    }

    const listContainer = document.getElementById('myApplicationsGrid');
    const paginationWrap = document.getElementById('applicationsPagination');
    const prevBtn = document.getElementById('prevPageBtn');
    const nextBtn = document.getElementById('nextPageBtn');
    const pageInfo = document.getElementById('pageInfoText');

    if (!listContainer) return;

    let schemeMeta = {};
    try {
        const metaRes = await fetch('/assets/data/scheme_meta.json');
        if (metaRes.ok) schemeMeta = await metaRes.json();
    } catch {
        schemeMeta = {};
    }

    function getSchemeTitle(code) {
        const lang = getLanguage();
        return schemeMeta[code]?.title?.[lang] || schemeMeta[code]?.title?.en || code;
    }

    const LIMIT = 10;
    let currentOffset = 0;
    let totalItems = 0;

    async function loadApplications() {
        showLoading(listContainer, 'Loading your submitted applications...');
        if (paginationWrap) paginationWrap.style.display = 'none';

        try {
            const data = await apiFetch(`/api/v1/citizens/${session.citizen_id}/applications?limit=${LIMIT}&offset=${currentOffset}`);
            hideLoading(listContainer);
            listContainer.innerHTML = '';

            const items = data.items || [];
            totalItems = data.total || items.length;

            if (items.length === 0) {
                const empty = document.createElement('div');
                empty.className = 'empty-state-card card-box text-center p-5';
                const icon = document.createElement('div');
                icon.className = 'empty-icon mb-2';
                icon.textContent = '📋';
                const h3 = document.createElement('h3');
                h3.textContent = 'No applications found';
                const p = document.createElement('p');
                p.className = 'text-muted';
                p.textContent = 'You have not submitted any statutory welfare applications yet.';
                const link = document.createElement('a');
                link.href = '/schemes';
                link.className = 'btn btn-primary mt-2';
                link.textContent = 'Browse Available Schemes →';

                empty.appendChild(icon);
                empty.appendChild(h3);
                empty.appendChild(p);
                empty.appendChild(link);
                listContainer.appendChild(empty);
                return;
            }

            items.forEach(app => {
                const card = document.createElement('div');
                card.className = 'application-card card-box mb-3 border';

                const header = document.createElement('div');
                header.className = 'd-flex justify-content-between align-items-center mb-2 flex-wrap gap-2';

                const refBadge = document.createElement('span');
                refBadge.className = 'badge bg-dark text-white px-2 py-1 font-monospace';
                refBadge.textContent = app.ref_no;

                const statusWrap = document.createElement('div');
                statusWrap.innerHTML = renderStatusBadge(app.status);

                header.appendChild(refBadge);
                header.appendChild(statusWrap);
                card.appendChild(header);

                const body = document.createElement('div');
                body.className = 'app-card-body my-2';

                const title = document.createElement('h4');
                title.className = 'mb-1';
                title.textContent = getSchemeTitle(app.scheme_code);

                const meta = document.createElement('p');
                meta.className = 'text-muted small mb-0';
                meta.textContent = `Domain: ${(app.domain || 'Welfare').toUpperCase()} | Submitted: ${formatDateTimeIST(app.created_at)}`;

                body.appendChild(title);
                body.appendChild(meta);
                card.appendChild(body);

                const footer = document.createElement('div');
                footer.className = 'app-card-footer mt-3 pt-2 border-top d-flex justify-content-end';

                const detailLink = document.createElement('a');
                detailLink.href = `/applications/${encodeURIComponent(app.ref_no)}`;
                detailLink.className = 'btn btn-sm btn-outline';
                detailLink.textContent = 'View Timeline & Tracking Details →';

                footer.appendChild(detailLink);
                card.appendChild(footer);

                listContainer.appendChild(card);
            });

            // Update pagination controls
            if (paginationWrap && totalItems > LIMIT) {
                paginationWrap.style.display = 'flex';
                const pageNum = Math.floor(currentOffset / LIMIT) + 1;
                const totalPages = Math.ceil(totalItems / LIMIT) || 1;
                if (pageInfo) pageInfo.textContent = `Showing page ${pageNum} of ${totalPages} (${totalItems} total)`;
                if (prevBtn) prevBtn.disabled = currentOffset <= 0;
                if (nextBtn) nextBtn.disabled = currentOffset + LIMIT >= totalItems;
            }
        } catch (err) {
            renderErrorPanel(listContainer, err, loadApplications);
        }
    }

    if (prevBtn) {
        prevBtn.addEventListener('click', () => {
            if (currentOffset >= LIMIT) {
                currentOffset -= LIMIT;
                loadApplications();
            }
        });
    }

    if (nextBtn) {
        nextBtn.addEventListener('click', () => {
            if (currentOffset + LIMIT < totalItems) {
                currentOffset += LIMIT;
                loadApplications();
            }
        });
    }

    await loadApplications();
});
