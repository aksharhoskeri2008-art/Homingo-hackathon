// JANASEVA AI - Citizen Layout Management
import { getSession, clearSession, apiFetch } from './api.js';

let notifPollInterval = null;

export async function pollNotificationCount(citizenId) {
    const badge = document.getElementById('notificationBadge');
    if (!badge || !citizenId) return;
    try {
        const res = await apiFetch(`/api/v1/citizens/${citizenId}/notifications?limit=20`);
        const unreadCount = typeof res.unread_count === 'number'
            ? res.unread_count
            : (res.items || []).filter(n => !n.read_at).length;
        if (unreadCount > 0) {
            badge.textContent = String(unreadCount);
            badge.style.display = 'inline-flex';
        } else {
            badge.style.display = 'none';
        }
    } catch {
        // ignore network poll errors silently
    }
}

document.addEventListener('DOMContentLoaded', () => {
    // Mobile navigation toggle
    const navToggle = document.getElementById('navToggle');
    const citizenNav = document.getElementById('citizenNav');
    if (navToggle && citizenNav) {
        navToggle.addEventListener('click', () => {
            citizenNav.classList.toggle('open');
        });
    }

    // Dynamic header authentication state
    const session = getSession();
    const isCitizen = session && session.role === 'citizen';
    const authHeader = document.getElementById('portalHeaderAuth');

    if (isCitizen) {
        document.querySelectorAll('.citizen-auth-only').forEach(el => {
            el.style.display = '';
        });
        document.querySelectorAll('.citizen-guest-only').forEach(el => {
            el.style.display = 'none';
        });

        if (authHeader) {
            authHeader.innerHTML = '';
            const greeting = document.createElement('span');
            greeting.className = 'user-greeting';
            greeting.textContent = `👤 ${session.name || 'Citizen'}`;

            const dashLink = document.createElement('a');
            dashLink.href = '/dashboard';
            dashLink.className = 'header-link';
            dashLink.textContent = 'Dashboard';

            const logoutBtn = document.createElement('button');
            logoutBtn.type = 'button';
            logoutBtn.className = 'header-link logout-btn';
            logoutBtn.textContent = 'Logout';
            logoutBtn.addEventListener('click', () => {
                clearSession();
                window.location.href = '/login';
            });

            authHeader.appendChild(greeting);
            authHeader.appendChild(dashLink);
            authHeader.appendChild(logoutBtn);
        }

        // Initial poll and recurring 15s poll
        if (session.citizen_id) {
            pollNotificationCount(session.citizen_id);
            if (!notifPollInterval) {
                notifPollInterval = setInterval(() => {
                    pollNotificationCount(session.citizen_id);
                }, 15000);
            }
        }
    } else {
        document.querySelectorAll('.citizen-auth-only').forEach(el => {
            el.style.display = 'none';
        });
        document.querySelectorAll('.citizen-guest-only').forEach(el => {
            el.style.display = '';
        });
    }
});
