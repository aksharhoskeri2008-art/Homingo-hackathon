// JANASEVA AI - Data Formatting and Status Badges (Asia/Kolkata)

import { t } from './i18n.js';
import { escapeHTML } from './api.js';

const IST_TIMEZONE = 'Asia/Kolkata';

/**
 * Format ISO datetime string or Date object to readable date in Asia/Kolkata timezone
 * @param {string | Date} val
 * @returns {string}
 */
export function formatDateIST(val) {
    if (!val) return '—';
    try {
        const date = typeof val === 'string' ? new Date(val) : val;
        if (isNaN(date.getTime())) return String(val);
        return new Intl.DateTimeFormat('en-IN', {
            timeZone: IST_TIMEZONE,
            day: '2-digit',
            month: 'short',
            year: 'numeric',
        }).format(date);
    } catch {
        return String(val);
    }
}

/**
 * Format ISO datetime string or Date object to readable date & time in Asia/Kolkata timezone
 * @param {string | Date} val
 * @returns {string}
 */
export function formatDateTimeIST(val) {
    if (!val) return '—';
    try {
        const date = typeof val === 'string' ? new Date(val) : val;
        if (isNaN(date.getTime())) return String(val);
        return new Intl.DateTimeFormat('en-IN', {
            timeZone: IST_TIMEZONE,
            day: '2-digit',
            month: 'short',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
            hour12: true,
        }).format(date);
    } catch {
        return String(val);
    }
}

/**
 * Format number as Indian Rupee currency (e.g. ₹2,50,000)
 * @param {number | string} amount
 * @returns {string}
 */
export function formatCurrencyINR(amount) {
    if (amount === null || amount === undefined || amount === '') return '—';
    const num = Number(amount);
    if (isNaN(num)) return String(amount);
    return new Intl.NumberFormat('en-IN', {
        style: 'currency',
        currency: 'INR',
        maximumFractionDigits: 0,
    }).format(num);
}

/**
 * Mapping of backend statuses to CSS classes and styling configurations
 */
export const STATUS_MAP = {
    // Application statuses
    AUTO_APPROVED: { class: 'status-auto-approved', variant: 'success', icon: '⚡' },
    APPROVED: { class: 'status-approved', variant: 'success', icon: '✓' },
    OFFICER_REVIEW: { class: 'status-review', variant: 'warning', icon: '⏳' },
    MISSING_DOCS: { class: 'status-missing', variant: 'danger', icon: '⚠️' },
    REJECTED: { class: 'status-rejected', variant: 'danger', icon: '✕' },
    SUBMITTED: { class: 'status-submitted', variant: 'info', icon: '📄' },
    DRAFT: { class: 'status-draft', variant: 'secondary', icon: '✏️' },

    // Document statuses
    VERIFIED: { class: 'status-verified', variant: 'success', icon: '✓' },
    NEEDS_REVIEW: { class: 'status-needs-review', variant: 'warning', icon: '🔍' },
    PENDING: { class: 'status-pending', variant: 'info', icon: '⏳' },
    SUPERSEDED: { class: 'status-superseded', variant: 'secondary', icon: '🔄' },

    // Appointment statuses
    BOOKED: { class: 'status-booked', variant: 'success', icon: '📅' },
    CANCELLED: { class: 'status-cancelled', variant: 'danger', icon: '🚫' },

    // Call summary & session statuses
    COMPLETED: { class: 'status-completed', variant: 'success', icon: '✓' },
    FAILED: { class: 'status-failed', variant: 'danger', icon: '⚠️' },
    ACTIVE: { class: 'status-active', variant: 'info', icon: '🟢' },
    ENDED: { class: 'status-ended', variant: 'secondary', icon: '⏹️' },
    DONE: { class: 'status-done', variant: 'success', icon: '✓' },
    DELIVERED: { class: 'status-delivered', variant: 'success', icon: '✓' },
};

/**
 * Get display config and localized label for any backend status
 * @param {string} status
 * @returns {{ label: string, class: string, variant: string, icon: string }}
 */
export function getStatusConfig(status) {
    const raw = String(status || '').toUpperCase();
    const config = STATUS_MAP[raw] || { class: 'status-default', variant: 'secondary', icon: '•' };
    const labelKey = `status.${raw}`;
    const label = t(labelKey);
    return {
        ...config,
        label: label === labelKey ? raw.replace(/_/g, ' ') : label,
    };
}

/**
 * Render an HTML status badge string safely escaped
 * @param {string} status
 * @returns {string}
 */
export function renderStatusBadge(status) {
    const cfg = getStatusConfig(status);
    return `<span class="status-badge ${escapeHTML(cfg.class)} status-${escapeHTML(cfg.variant)}"><span class="badge-icon">${escapeHTML(cfg.icon)}</span> ${escapeHTML(cfg.label)}</span>`;
}

/**
 * Create a DOM status badge element
 * @param {string} status
 * @returns {HTMLElement}
 */
export function createStatusBadgeElement(status) {
    const cfg = getStatusConfig(status);
    const badge = document.createElement('span');
    badge.className = `status-badge ${cfg.class} status-${cfg.variant}`;
    const iconSpan = document.createElement('span');
    iconSpan.className = 'badge-icon';
    iconSpan.textContent = cfg.icon;
    badge.appendChild(iconSpan);
    badge.appendChild(document.createTextNode(` ${cfg.label}`));
    return badge;
}

/**
 * Format criterion expected string (e.g. "lte 150000") in plain words
 * @param {string} expected
 * @param {string} field
 * @returns {string}
 */
export function formatCriterionExpected(expected, field = '') {
    if (expected === null || expected === undefined || expected === '') return '—';
    if (typeof expected !== 'string') return String(expected);

    const trimmed = expected.trim();
    const match = trimmed.match(/^([a-zA-Z_]+)\s+(.+)$/);
    if (!match) return trimmed;

    const op = match[1].toLowerCase();
    let target = match[2].trim();

    const opLabels = {
        lte: 'at most',
        gte: 'at least',
        lt: 'less than',
        gt: 'greater than',
        eq: 'must be',
        in: 'one of',
        ne: 'not equal to',
    };
    const opText = opLabels[op] || op;

    const f = String(field || '').toLowerCase();
    if (target.toLowerCase() === 'true') {
        target = 'Yes';
    } else if (target.toLowerCase() === 'false') {
        target = 'No';
    } else if (op === 'in') {
        target = target.replace(/[\[\]'"`]/g, '').split(',').map(s => s.trim()).filter(Boolean).join(', ');
    } else {
        const num = Number(target);
        if (!isNaN(num) && target !== '') {
            target = new Intl.NumberFormat('en-IN').format(num);
            if (f.includes('percentage') || f === 'score') {
                target += '%';
            }
        }
    }

    return `${opText} ${target}`;
}

/**
 * Format criterion actual value for the given field
 * @param {*} actual
 * @param {string} field
 * @returns {string}
 */
export function formatCriterionActual(actual, field = '') {
    if (actual === null || actual === undefined) {
        return 'N/A';
    }

    const f = String(field || '').toLowerCase();

    // Booleans
    if (typeof actual === 'boolean') {
        return actual ? 'Yes' : 'No';
    }
    if (typeof actual === 'string' && (actual.toLowerCase() === 'true' || actual.toLowerCase() === 'false')) {
        return actual.toLowerCase() === 'true' ? 'Yes' : 'No';
    }

    // Income / Currency fields: in rupees with Indian digit grouping
    if (f.includes('income') || f.includes('salary') || f.includes('budget') || f === 'annual_income') {
        return formatCurrencyINR(actual);
    }

    // Dates
    if (f.includes('date') || f === 'dob' || (typeof actual === 'string' && /^\d{4}-\d{2}-\d{2}/.test(actual))) {
        return formatDateIST(actual);
    }

    // Percentages
    if (f.includes('percentage') || f === 'score') {
        const num = Number(actual);
        if (!isNaN(num)) {
            return `${num}%`;
        }
    }

    // Numbers with Indian digit grouping
    if (typeof actual === 'number') {
        return new Intl.NumberFormat('en-IN').format(actual);
    }

    return String(actual);
}

/**
 * Format document type identifier into friendly human-readable title
 * @param {string} docType
 * @returns {string}
 */
export function formatDocType(docType) {
    if (!docType) return 'Vault Document';
    const names = {
        aadhaar: 'Aadhaar Card',
        income: 'Income Certificate',
        caste: 'Caste Certificate',
        domicile: 'Domicile Certificate',
        marksheet: 'Academic Marksheet',
        shop_lease: 'Shop Lease / Rent Agreement',
        disability: 'Disability Certificate',
        ration: 'Ration Card',
    };
    return names[docType.toLowerCase()] || docType.replace(/_/g, ' ').toUpperCase();
}

/**
 * Resolve friendly source name for a criterion
 * @param {object} criterion
 * @param {Array} vaultDocs
 * @param {boolean} isOfficer
 * @returns {string}
 */
export function resolveCriterionSource(criterion, vaultDocs = [], isOfficer = false) {
    if (!criterion) return 'Vault Record';
    if (criterion.source === 'self_declared') {
        return 'Self-declared';
    }

    // Officer API adds a source_document object
    if (isOfficer || criterion.source_document) {
        const src = criterion.source_document;
        if (src && src.doc_type) {
            return formatDocType(src.doc_type);
        }
    }

    // Citizen pages resolve source_doc_id from vault documents
    if (criterion.source_doc_id != null) {
        const idNum = Number(criterion.source_doc_id);
        const matched = Array.isArray(vaultDocs) ? vaultDocs.find(d => d.id === idNum || String(d.id) === String(criterion.source_doc_id)) : null;
        if (matched && matched.doc_type) {
            return formatDocType(matched.doc_type);
        }
        return `Document #${criterion.source_doc_id}`;
    }

    if (criterion.source_doc) {
        return typeof criterion.source_doc === 'string' ? formatDocType(criterion.source_doc) : 'Vault Document';
    }

    return 'Vault Record';
}
