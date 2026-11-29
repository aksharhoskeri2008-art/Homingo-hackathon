// JANASEVA AI - Citizen Home Page
import { apiFetch } from '../api.js';

document.addEventListener('DOMContentLoaded', async () => {
    // Populate featured schemes if container exists
    const featuredList = document.getElementById('featuredSchemesList');
    if (featuredList) {
        try {
            const data = await apiFetch('/api/v1/schemes?limit=6');
            const schemes = data.items || data;
            if (Array.isArray(schemes) && schemes.length > 0) {
                featuredList.innerHTML = '';
                schemes.forEach(s => {
                    const card = document.createElement('div');
                    card.className = 'scheme-card filterable-card';

                    const title = document.createElement('h3');
                    title.textContent = s.title;

                    const desc = document.createElement('p');
                    desc.textContent = s.description;

                    const link = document.createElement('a');
                    link.href = `/schemes/${encodeURIComponent(s.code)}`;
                    link.className = 'btn-sm btn-outline';
                    link.textContent = 'View Details & Apply →';

                    card.appendChild(title);
                    card.appendChild(desc);
                    card.appendChild(link);
                    featuredList.appendChild(card);
                });
            }
        } catch {
            // Keep default placeholder cards
        }
    }
});
