// JANASEVA AI - Schemes Catalog & Discovery
import { apiFetch, getSession } from '../api.js';
import { getLanguage, t } from '../i18n.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';

document.addEventListener('DOMContentLoaded', async () => {
    const listContainer = document.getElementById('schemesGrid');
    const searchInput = document.getElementById('schemeSearchInput');
    const domainTabs = document.querySelectorAll('#domainTabs .cat-pill');

    let allSchemes = [];
    let schemeMeta = {};
    let verifiedDocTypes = new Set();
    let selectedDomain = '';

    const session = getSession();
    const isCitizen = session && session.role === 'citizen';

    // 1. Load Localized Scheme Metadata
    try {
        const metaRes = await fetch('/assets/data/scheme_meta.json');
        if (metaRes.ok) {
            schemeMeta = await metaRes.json();
        }
    } catch {
        schemeMeta = {};
    }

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

    function getMeta(code) {
        const lang = getLanguage();
        const entry = schemeMeta[code];
        if (!entry) return null;
        return {
            title: entry.title?.[lang] || entry.title?.en,
            description: entry.short_description?.[lang] || entry.short_description?.en,
            benefits: entry.benefits?.[lang] || entry.benefits?.en,
            category: entry.category?.[lang] || entry.category?.en,
        };
    }

    function renderSchemes(schemes) {
        if (!listContainer) return;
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
            const meta = getMeta(s.code);
            const card = document.createElement('div');
            card.className = 'scheme-catalog-card filterable-card card-box mb-4';

            // Top Header
            const header = document.createElement('div');
            header.className = 'scheme-card-top d-flex justify-content-between align-items-center mb-2';

            const badge = document.createElement('span');
            badge.className = 'cat-badge';
            badge.textContent = (meta?.category || s.domain || 'Welfare').toUpperCase();

            const codeSpan = document.createElement('code');
            codeSpan.className = 'scheme-code-badge';
            codeSpan.textContent = s.code;

            header.appendChild(badge);
            header.appendChild(codeSpan);
            card.appendChild(header);

            // Title
            const title = document.createElement('h3');
            title.className = 'scheme-title';
            title.textContent = meta?.title || s.name || s.title || s.code;
            card.appendChild(title);

            // Description
            const desc = document.createElement('p');
            desc.className = 'scheme-desc text-muted mb-3';
            desc.textContent = meta?.description || s.description || 'Statutory government social benefit program.';
            card.appendChild(desc);

            // Benefits highlight
            if (meta?.benefits || s.benefits) {
                const benBox = document.createElement('div');
                benBox.className = 'scheme-benefit-box mb-3 p-3 bg-light rounded';
                const benLabel = document.createElement('strong');
                benLabel.className = 'd-block text-primary mb-1';
                benLabel.textContent = 'Key Statutory Benefit:';
                const benText = document.createElement('p');
                benText.className = 'mb-0';
                benText.textContent = meta?.benefits || s.benefits;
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
                    const formattedDocName = docType.replace(/_/g, ' ').toUpperCase();

                    if (isVerified) {
                        pill.className = 'badge bg-success-subtle text-success border border-success';
                        pill.textContent = `✓ ${formattedDocName} (Verified in Vault)`;
                    } else {
                        pill.className = 'badge bg-secondary-subtle text-secondary border';
                        pill.textContent = `⚠️ ${formattedDocName}`;
                    }
                    pillsWrap.appendChild(pill);
                });

                docsWrap.appendChild(pillsWrap);
                card.appendChild(docsWrap);
            }

            // Actions Bar
            const actions = document.createElement('div');
            actions.className = 'card-actions d-flex gap-2 mt-3';

            const detailsBtn = document.createElement('a');
            detailsBtn.href = `/schemes/${encodeURIComponent(s.code)}`;
            detailsBtn.className = 'btn btn-outline';
            detailsBtn.textContent = 'View Details & Eligibility →';

            const applyBtn = document.createElement('a');
            applyBtn.href = `/apply/${encodeURIComponent(s.code)}`;
            applyBtn.className = 'btn btn-primary';
            applyBtn.textContent = t('action.apply_now') || 'Apply Now';

            actions.appendChild(detailsBtn);
            actions.appendChild(applyBtn);
            card.appendChild(actions);

            listContainer.appendChild(card);
        });
    }

    function filterAndRender() {
        const q = (searchInput?.value || '').trim().toLowerCase();
        const filtered = allSchemes.filter(s => {
            const matchesDomain = !selectedDomain || s.domain === selectedDomain;
            if (!matchesDomain) return false;
            if (!q) return true;

            const meta = getMeta(s.code);
            const title = (meta?.title || s.name || s.title || s.code).toLowerCase();
            const desc = (meta?.description || s.description || '').toLowerCase();
            const ben = (meta?.benefits || s.benefits || '').toLowerCase();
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
