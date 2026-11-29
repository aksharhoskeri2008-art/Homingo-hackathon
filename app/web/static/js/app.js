// JANASEVA AI - Core App Initialization Module
import { getSession, clearSession } from './api.js';
import { applyTranslations } from './i18n.js';

document.addEventListener('DOMContentLoaded', () => {
    applyTranslations();

    // Global navigation active state highlighting
    const currentPage = document.body.getAttribute('data-page');
    if (currentPage) {
        document.querySelectorAll(`[data-nav="${currentPage}"]`).forEach(el => el.classList.add('active'));
        document.querySelectorAll(`[data-officer-nav="${currentPage}"]`).forEach(el => el.classList.add('active'));
    }
});
