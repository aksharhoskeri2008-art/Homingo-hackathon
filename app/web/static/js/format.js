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
