// JANASEVA AI - Citizen Notifications Page
import { apiFetch, getSession } from '../api.js';
import { formatDateTimeIST } from '../format.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';
import { pollNotificationCount } from '../citizen.js';
import { t } from '../i18n.js';

function getNotificationHeading(type) {
    if (!type) return t('notif.title_default');
    const key = `notif.type.${type.toUpperCase()}`;
    const translated = t(key);
    if (translated && translated !== key) return translated;
    return type.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
}

let currentFilter = 'all';
let allNotifications = [];

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'citizen') {
        window.location.href = '/login';
        return;
    }

    const container = document.getElementById('notificationsList');
    const tabs = document.querySelectorAll('#notifFilterTabs .tab-btn');

    tabs.forEach(btn => {
        btn.addEventListener('click', () => {
            tabs.forEach(t => t.classList.remove('active'));
            btn.classList.add('active');
            currentFilter = btn.dataset.filter;
            renderList(container, session.citizen_id);
        });
    });

    await loadNotifications(container, session.citizen_id);
});

async function loadNotifications(container, citizenId) {
    if (!container) return;
    showLoading(container, 'Loading your alerts & notifications...');

    try {
        const res = await apiFetch(`/api/v1/citizens/${citizenId}/notifications?limit=50`);
        hideLoading(container);
        allNotifications = Array.isArray(res.items) ? res.items : [];
        updateSummary(res.unread_count ?? allNotifications.filter(n => !n.read_at).length);
        renderList(container, citizenId);
    } catch (err) {
        renderErrorPanel(container, err, () => loadNotifications(container, citizenId));
    }
}

function updateSummary(unreadCount) {
    const summaryEl = document.getElementById('notifStatusSummary');
    if (!summaryEl) return;
    if (unreadCount > 0) {
        summaryEl.textContent = `${unreadCount} unread update${unreadCount === 1 ? '' : 's'}`;
    } else {
        summaryEl.textContent = 'All notifications read';
    }
}

function renderList(container, citizenId) {
    container.innerHTML = '';

    const filtered = currentFilter === 'unread'
        ? allNotifications.filter(n => !n.read_at)
        : allNotifications;

    if (filtered.length === 0) {
        const empty = document.createElement('div');
        empty.className = 'empty-state p-4 text-center';
        empty.textContent = currentFilter === 'unread'
            ? 'No unread notifications.'
            : 'You have no notifications yet.';
        container.appendChild(empty);
        return;
    }

    filtered.forEach(n => {
        const isUnread = !n.read_at;
        const card = document.createElement('div');
        card.className = `notification-card ${isUnread ? 'unread' : 'read'}`;

        const header = document.createElement('div');
        header.className = 'notif-header';

        const titleWrapper = document.createElement('div');
        titleWrapper.className = 'notif-title-wrapper';

        const typeBadge = document.createElement('span');
        typeBadge.className = 'badge badge-info me-2';
        typeBadge.textContent = (n.type || 'NOTIFICATION').replace(/_/g, ' ');

        const titleSpan = document.createElement('strong');
        titleSpan.textContent = getNotificationHeading(n.type);

        titleWrapper.appendChild(typeBadge);
        titleWrapper.appendChild(titleSpan);

        if (isUnread) {
            const unreadBadge = document.createElement('span');
            unreadBadge.className = 'badge badge-warning ms-2';
            unreadBadge.textContent = 'New';
            titleWrapper.appendChild(unreadBadge);
        }

        const timeSpan = document.createElement('span');
        timeSpan.className = 'notif-time text-muted';
        timeSpan.textContent = formatDateTimeIST(n.created_at);

        header.appendChild(titleWrapper);
        header.appendChild(timeSpan);

        const body = document.createElement('div');
        body.className = 'notif-body mt-2';

        const messageP = document.createElement('p');
        messageP.className = 'notif-message';
        messageP.textContent = n.message || '';
        body.appendChild(messageP);

        const actions = document.createElement('div');
        actions.className = 'notif-actions mt-3';

        if (n.ref_no) {
            const viewLink = document.createElement('a');
            viewLink.href = `/applications/${encodeURIComponent(n.ref_no)}`;
            viewLink.className = 'btn btn-outline btn-sm me-2';
            viewLink.textContent = `View Application (${n.ref_no})`;
            actions.appendChild(viewLink);
        }

        if (isUnread) {
            const markBtn = document.createElement('button');
            markBtn.type = 'button';
            markBtn.className = 'btn btn-secondary btn-sm';
            markBtn.textContent = 'Mark as read';
            markBtn.addEventListener('click', async () => {
                markBtn.disabled = true;
                markBtn.textContent = 'Updating...';
                try {
                    await apiFetch(`/api/v1/citizens/${citizenId}/notifications/${n.id}/read`, {
                        method: 'POST'
                    });
                    n.read_at = new Date().toISOString();
                    const unreadCount = allNotifications.filter(item => !item.read_at).length;
                    updateSummary(unreadCount);
                    pollNotificationCount(citizenId);
                    renderList(container, citizenId);
                } catch {
                    markBtn.disabled = false;
                    markBtn.textContent = 'Mark as read';
                }
            });
            actions.appendChild(markBtn);
        }

        card.appendChild(header);
        card.appendChild(body);
        if (actions.children.length > 0) {
            card.appendChild(actions);
        }

        container.appendChild(card);
    });
}
