// JANASEVA AI - Officer Layout Management
import { getSession, clearSession } from './api.js';

document.addEventListener('DOMContentLoaded', () => {
    // Mobile / small screen sidebar toggle
    const toggleBtn = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('officerSidebar');
    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener('click', () => {
            sidebar.classList.toggle('open');
        });
    }

    const session = getSession();
    const isOfficer = session && session.role === 'officer';
    const isLoginPage = window.location.pathname === '/officer/login';

    if (!isOfficer && !isLoginPage) {
        window.location.href = '/officer/login';
        return;
    }

    if (isOfficer) {
        const sidebarName = document.getElementById('sidebarOfficerName');
        if (sidebarName) {
            sidebarName.textContent = session.name || 'Officer';
        }
        const topbarName = document.getElementById('topbarOfficerName');
        if (topbarName) {
            topbarName.textContent = session.name || 'Officer';
        }
    }

    const logoutBtn = document.getElementById('officerLogoutBtn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', () => {
            clearSession();
            window.location.href = '/officer/login';
        });
    }
});
