// JANASEVA AI - Citizen Home Page
import { apiFetch } from '../api.js';
import { getLanguage, t } from '../i18n.js';
import { loadSchemeMeta, schemeTitle, schemeDescription, schemeCategory } from '../scheme_meta.js';

let cachedSchemes = null;

function renderSkeleton(container) {
    container.innerHTML = '';
    for (let i = 0; i < 6; i++) {
        const skeletonCard = document.createElement('div');
        skeletonCard.className = 'scheme-card skeleton-card filterable-card';
        skeletonCard.innerHTML = `
            <div class="skeleton-line skeleton-badge"></div>
            <div class="skeleton-line skeleton-title"></div>
            <div class="skeleton-line skeleton-text"></div>
            <div class="skeleton-line skeleton-text-short"></div>
            <div class="skeleton-line skeleton-btn"></div>
        `;
        container.appendChild(skeletonCard);
    }
}

function renderError(container, onRetry) {
    container.innerHTML = '';
    const errBox = document.createElement('div');
    errBox.className = 'error-panel alert alert-danger text-center';

    const p = document.createElement('p');
    p.textContent = t('error.network') || 'Failed to load welfare schemes. Please check your connection.';

    const retryBtn = document.createElement('button');
    retryBtn.className = 'btn btn-outline btn-sm retry-btn';
    retryBtn.textContent = t('action.retry') || 'Retry';
    retryBtn.addEventListener('click', onRetry);

    errBox.appendChild(p);
    errBox.appendChild(retryBtn);
    container.appendChild(errBox);
}

function renderSchemes(container, schemes) {
    const lang = getLanguage();
    container.innerHTML = '';

    const first6 = (schemes || []).slice(0, 6);
    first6.forEach(s => {
        const card = document.createElement('div');
        card.className = 'scheme-card filterable-card';

        // Category Badge
        const header = document.createElement('div');
        header.className = 'scheme-card-header';
        const badge = document.createElement('span');
        badge.className = 'cat-badge badge-category';
        badge.textContent = schemeCategory(s, lang).toUpperCase();
        header.appendChild(badge);
        card.appendChild(header);

        // Localized Title
        const title = document.createElement('h3');
        title.className = 'scheme-title';
        title.textContent = schemeTitle(s, lang);
        card.appendChild(title);

        // Short Description
        const desc = document.createElement('p');
        desc.className = 'scheme-desc';
        desc.textContent = schemeDescription(s, lang);
        card.appendChild(desc);

        // View Details & Apply Link
        const actionWrap = document.createElement('div');
        actionWrap.className = 'scheme-card-action';
        const link = document.createElement('a');
        link.href = `/schemes/${encodeURIComponent(s.code)}`;
        link.className = 'btn-sm btn-outline scheme-apply-link';
        link.textContent = t('home.featured.card_cta');
        actionWrap.appendChild(link);
        card.appendChild(actionWrap);

        container.appendChild(card);
    });
}

async function loadAndRenderHomeSchemes(container) {
    renderSkeleton(container);
    try {
        await loadSchemeMeta();
        const data = await apiFetch('/api/v1/schemes');
        const list = Array.isArray(data) ? data : (data.items || []);
        cachedSchemes = list;
        renderSchemes(container, cachedSchemes);
    } catch {
        renderError(container, () => loadAndRenderHomeSchemes(container));
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const featuredList = document.getElementById('featuredSchemesList');
    if (featuredList) {
        loadAndRenderHomeSchemes(featuredList);

        window.addEventListener('languagechange', () => {
            if (cachedSchemes) {
                renderSchemes(featuredList, cachedSchemes);
            }
        });
    }
});
