// JANASEVA AI - Schemes Catalog & Discovery
import { apiFetch, getSession } from '../api.js';
import { getLanguage, t } from '../i18n.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';
import {
    loadSchemeMeta,
    schemeTitle,
    schemeDescription,
    schemeBenefits,
    schemeCategory,
} from '../scheme_meta.js';

document.addEventListener('DOMContentLoaded', async () => {
    const listContainer = document.getElementById('schemesGrid');
    const searchInput = document.getElementById('schemeSearchInput');
    const domainTabs = document.querySelectorAll('#domainTabs .cat-pill');

    let allSchemes = [];
    let verifiedDocTypes = new Set();
    let selectedDomain = '';

    const session = getSession();
    const isCitizen = session && session.role === 'citizen';

    // 1. Load Localized Scheme Metadata
    await loadSchemeMeta();

    // 2. Load Citizen Vault to detect already VERIFIED documents
    if (isCitizen && session.citizen_id) {
        try {
            const vault = await apiFetch(`/api/v1/citizens/${session.citizen_id}/vault`);
            const docs = vault.documents || [];
            docs.forEach(d => {
                if (d.status === 'VERIFIED') {
                    verifiedDocTypes.add(d.doc_type);
                }
            });
        } catch {
            // Vault unreadable or citizen has no docs yet
        }
    }

    function renderSchemes(schemes) {
        if (!listContainer) return;
        const lang = getLanguage();
        listContainer.innerHTML = '';

        if (schemes.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'empty-state-card text-center p-5';
            const icon = document.createElement('div');
            icon.className = 'empty-icon mb-2';
            icon.textContent = '🔍';
            const msg = document.createElement('h3');
            msg.textContent = 'No schemes found';
            const sub = document.createElement('p');
            sub.textContent = 'Try choosing a different domain or clearing your search term.';
            empty.appendChild(icon);
            empty.appendChild(msg);
            empty.appendChild(sub);
            listContainer.appendChild(empty);
            return;
        }

        schemes.forEach(s => {
            const card = document.createElement('div');
            card.className = 'scheme-catalog-card filterable-card card-box mb-4';

            // Top Header
            const header = document.createElement('div');
            header.className = 'scheme-card-top d-flex justify-content-between align-items-center mb-2';

            const badge = document.createElement('span');
            badge.className = 'cat-badge';
            badge.textContent = schemeCategory(s, lang).toUpperCase();

            const codeSpan = document.createElement('code');
            codeSpan.className = 'scheme-code-badge';
            codeSpan.textContent = s.code;

            header.appendChild(badge);
            header.appendChild(codeSpan);
            card.appendChild(header);

            // Title
            const title = document.createElement('h3');
            title.className = 'scheme-title';
            title.textContent = schemeTitle(s, lang);
            card.appendChild(title);

            // Description
            const desc = document.createElement('p');
            desc.className = 'scheme-desc text-muted mb-3';
            desc.textContent = schemeDescription(s, lang) || 'Statutory government social benefit program.';
            card.appendChild(desc);

            // Benefits highlight
            const benefitsText = schemeBenefits(s, lang);
            if (benefitsText) {
                const benBox = document.createElement('div');
                benBox.className = 'scheme-benefit-box mb-3 p-3 bg-light rounded';
                const benLabel = document.createElement('strong');
                benLabel.className = 'd-block text-primary mb-1';
                benLabel.textContent = 'Key Statutory Benefit:';
                const benText = document.createElement('p');
                benText.className = 'mb-0';
                benText.textContent = benefitsText;
                benBox.appendChild(benLabel);
                benBox.appendChild(benText);
                card.appendChild(benBox);
            }

            // Required Documents with Verified Badges
            const reqDocs = s.required_docs || [];
            if (reqDocs.length > 0) {
                const docsWrap = document.createElement('div');
                docsWrap.className = 'required-docs-section mb-3';

                const docsLabel = document.createElement('strong');
                docsLabel.className = 'd-block mb-1';
                docsLabel.textContent = 'Required Vault Documents:';
                docsWrap.appendChild(docsLabel);

                const pillsWrap = document.createElement('div');
                pillsWrap.className = 'docs-pills-list d-flex flex-wrap gap-2';

                reqDocs.forEach(docType => {
                    const pill = document.createElement('span');
                    const isVerified = verifiedDocTypes.has(docType);

                    if (isVerified) {
                        pill.className = 'badge bg-success-subtle text-success border border-success px-2 py-1 rounded d-inline-flex align-items-center gap-1';
                        pill.innerHTML = `<span class="badge-dot bg-success"></span> ${docType} <span class="badge-verified-check">✓</span>`;
                    } else {
                        pill.className = 'badge bg-secondary-subtle text-secondary border px-2 py-1 rounded';
                        pill.textContent = docType;
                    }
                    pillsWrap.appendChild(pill);
                });
                docsWrap.appendChild(pillsWrap);
                card.appendChild(docsWrap);
            }

            // Action Buttons
            const actions = document.createElement('div');
            actions.className = 'scheme-actions d-flex gap-2 mt-auto pt-2 border-top';

            const detailsBtn = document.createElement('a');
            detailsBtn.href = `/schemes/${encodeURIComponent(s.code)}`;
            detailsBtn.className = 'btn btn-outline btn-sm';
            detailsBtn.textContent = t('action.view_details') || 'Check Eligibility & Details';

            const applyBtn = document.createElement('a');
            applyBtn.href = `/apply/${encodeURIComponent(s.code)}`;
            applyBtn.className = 'btn btn-primary btn-sm';
            applyBtn.textContent = t('action.apply_now') || 'Apply Now';

            actions.appendChild(detailsBtn);
            actions.appendChild(applyBtn);
            card.appendChild(actions);

            listContainer.appendChild(card);
        });
    }

    function filterAndRender() {
        const lang = getLanguage();
        const q = (searchInput?.value || '').trim().toLowerCase();
        const filtered = allSchemes.filter(s => {
            const matchesDomain = !selectedDomain || s.domain === selectedDomain;
            if (!matchesDomain) return false;
            if (!q) return true;

            const title = schemeTitle(s, lang).toLowerCase();
            const desc = schemeDescription(s, lang).toLowerCase();
            const ben = schemeBenefits(s, lang).toLowerCase();
            return title.includes(q) || desc.includes(q) || ben.includes(q) || s.code.toLowerCase().includes(q);
        });
        renderSchemes(filtered);
    }

    // Tab buttons event listeners
    domainTabs.forEach(tab => {
        tab.addEventListener('click', () => {
            domainTabs.forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            selectedDomain = tab.getAttribute('data-domain') || '';
            filterAndRender();
        });
    });

    if (searchInput) {
        searchInput.addEventListener('input', filterAndRender);
    }

    window.addEventListener('languagechange', () => {
        filterAndRender();
    });

    // 3. Fetch Schemes from backend API
    showLoading(listContainer, 'Loading welfare schemes catalog...');
    try {
        const schemes = await apiFetch('/api/v1/schemes');
        hideLoading(listContainer);
        allSchemes = Array.isArray(schemes) ? schemes : [];
        filterAndRender();
    } catch (err) {
        renderErrorPanel(listContainer, err, () => window.location.reload());
    }
});
