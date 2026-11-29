// JANASEVA AI - Citizen Dashboard
import { apiFetch, getSession } from '../api.js';
import { createStatusBadgeElement, formatDateIST } from '../format.js';
import { renderErrorPanel, showLoading, hideLoading } from '../ui.js';
import { getLang } from '../i18n.js';

let schemeMeta = null;

async function loadSchemeMeta() {
    if (schemeMeta) return schemeMeta;
    try {
        const res = await fetch('/assets/data/scheme_meta.json');
        if (res.ok) {
            schemeMeta = await res.json();
        }
    } catch {
        schemeMeta = {};
    }
    return schemeMeta || {};
}

function getLocalizedSchemeTitle(code, lang) {
    if (schemeMeta && schemeMeta[code]) {
        const meta = schemeMeta[code];
        if (meta.title && meta.title[lang]) return meta.title[lang];
        if (meta.title && meta.title.en) return meta.title.en;
    }
    return code;
}

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    if (!session || session.role !== 'citizen') {
        window.location.href = '/login';
        return;
    }

    const citizenId = session.citizen_id;
    const lang = getLang();

    const greetingName = document.getElementById('citizenGreetingName');
    if (greetingName && session.name) {
        greetingName.textContent = session.name;
    }

    const container = document.querySelector('.dashboard-container');
    const recentAppsContainer = document.getElementById('recentApplicationsList');

    await loadSchemeMeta();
    await loadDashboardData(citizenId, lang, container, recentAppsContainer);
});

async function loadDashboardData(citizenId, lang, container, recentAppsContainer) {
    if (recentAppsContainer) {
        showLoading(recentAppsContainer, 'Loading your dashboard...');
    }

    try {
        // Fetch real data in parallel
        const [schemesRes, vaultRes, appsRes, notifsRes] = await Promise.allSettled([
            apiFetch('/api/v1/schemes'),
            apiFetch(`/api/v1/citizens/${citizenId}/vault`),
            apiFetch(`/api/v1/citizens/${citizenId}/applications?limit=5`),
            apiFetch(`/api/v1/citizens/${citizenId}/notifications?limit=20`)
        ]);

        if (recentAppsContainer) {
            hideLoading(recentAppsContainer);
        }

        // 1. Schemes Count
        const statSchemes = document.getElementById('statSchemesCount');
        if (statSchemes) {
            if (schemesRes.status === 'fulfilled' && Array.isArray(schemesRes.value)) {
                statSchemes.textContent = String(schemesRes.value.length);
            } else {
                statSchemes.textContent = '0';
            }
        }

        // 2. Vault Documents Count
        const statDocs = document.getElementById('statDocsCount');
        if (statDocs) {
            if (vaultRes.status === 'fulfilled' && vaultRes.value) {
                const docs = Array.isArray(vaultRes.value.documents) ? vaultRes.value.documents : [];
                const verifiedCount = docs.filter(d => d.status === 'VERIFIED').length;
                statDocs.textContent = String(verifiedCount);
            } else {
                statDocs.textContent = '0';
            }
        }

        // 3. Applications Count & List
        let applications = [];
        let totalApps = 0;
        const statApps = document.getElementById('statAppsCount');
        if (appsRes.status === 'fulfilled' && appsRes.value) {
            applications = Array.isArray(appsRes.value.items) ? appsRes.value.items : [];
            totalApps = typeof appsRes.value.total === 'number' ? appsRes.value.total : applications.length;
            if (statApps) {
                statApps.textContent = String(totalApps);
            }
        } else if (statApps) {
            statApps.textContent = '0';
        }

        // 4. Notifications Count
        const statNotifs = document.getElementById('statNotifsCount');
        if (statNotifs) {
            if (notifsRes.status === 'fulfilled' && notifsRes.value) {
                const unread = typeof notifsRes.value.unread_count === 'number'
                    ? notifsRes.value.unread_count
                    : (notifsRes.value.items || []).filter(n => !n.read_at).length;
                statNotifs.textContent = String(unread);
            } else {
                statNotifs.textContent = '0';
            }
        }

        // Check for MISSING_DOCS alert banner
        const missingDocApp = applications.find(a => a.status === 'MISSING_DOCS');
        const alertBanner = document.getElementById('dashboardAlertBanner');
        if (alertBanner) {
            if (missingDocApp) {
                alertBanner.innerHTML = '';
                const alertBox = document.createElement('div');
                alertBox.className = 'alert-banner alert-warning';
                alertBox.style.cssText = 'background: #fffbeb; border: 1px solid #fde68a; border-left: 4px solid #f59e0b; padding: 1rem; border-radius: 6px; display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap;';

                const alertText = document.createElement('div');
                const titleStrong = document.createElement('strong');
                titleStrong.textContent = `Action Required: Application ${missingDocApp.ref_no} needs documents.`;
                const subSpan = document.createElement('div');
                subSpan.className = 'text-muted';
                subSpan.style.fontSize = '0.9rem';
                subSpan.textContent = 'Please upload the missing certificates so the officer can continue review.';
                alertText.appendChild(titleStrong);
                alertText.appendChild(subSpan);

                const alertBtn = document.createElement('a');
                alertBtn.href = `/applications/${encodeURIComponent(missingDocApp.ref_no)}`;
                alertBtn.className = 'btn btn-primary btn-sm';
                alertBtn.textContent = 'Upload Documents';

                alertBox.appendChild(alertText);
                alertBox.appendChild(alertBtn);
                alertBanner.appendChild(alertBox);
                alertBanner.style.display = 'block';
            } else {
                alertBanner.style.display = 'none';
            }
        }

        // Render Recent Applications
        if (recentAppsContainer) {
            recentAppsContainer.innerHTML = '';

            if (applications.length === 0) {
                const empty = document.createElement('div');
                empty.className = 'empty-state p-4 text-center';
                const p = document.createElement('p');
                p.textContent = 'No applications submitted yet. Browse government schemes to apply!';
                const link = document.createElement('a');
                link.href = '/schemes';
                link.className = 'btn btn-primary btn-sm mt-2';
                link.textContent = 'Browse Schemes';
                empty.appendChild(p);
                empty.appendChild(link);
                recentAppsContainer.appendChild(empty);
            } else {
                applications.forEach(app => {
                    const row = document.createElement('div');
                    row.className = 'dashboard-app-item';
                    row.style.cssText = 'background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 1rem 1.25rem; margin-bottom: 0.75rem; display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap;';

                    const leftInfo = document.createElement('div');
                    leftInfo.className = 'app-item-info';

                    const refStrong = document.createElement('strong');
                    refStrong.style.cssText = 'display: block; font-size: 1.05rem; color: #1e293b;';
                    refStrong.textContent = app.ref_no;

                    const metaSub = document.createElement('div');
                    metaSub.className = 'text-muted';
                    metaSub.style.fontSize = '0.85rem';
                    const schemeTitle = getLocalizedSchemeTitle(app.scheme_code, lang);
                    metaSub.textContent = `${schemeTitle} • Submitted on ${formatDateIST(app.created_at)}`;

                    leftInfo.appendChild(refStrong);
                    leftInfo.appendChild(metaSub);

                    const rightStatus = document.createElement('div');
                    rightStatus.className = 'app-item-status';
                    rightStatus.style.cssText = 'display: flex; align-items: center; gap: 0.75rem;';

                    const badge = createStatusBadgeElement(app.status);
                    rightStatus.appendChild(badge);

                    const trackLink = document.createElement('a');
                    trackLink.href = `/applications/${encodeURIComponent(app.ref_no)}`;
                    trackLink.className = 'btn-sm btn-outline';
                    trackLink.textContent = 'Track';
                    rightStatus.appendChild(trackLink);

                    row.appendChild(leftInfo);
                    row.appendChild(rightStatus);
                    recentAppsContainer.appendChild(row);
                });
            }
        }
    } catch (err) {
        if (recentAppsContainer) {
            renderErrorPanel(recentAppsContainer, err, () => window.location.reload());
        }
    }
}
