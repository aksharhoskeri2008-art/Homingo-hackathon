// JANASEVA AI - UI Component Utilities (Toasts, Error Panels, Loaders, Dialogs)

import { escapeHTML, popFlashMessage } from './api.js';
import { t } from './i18n.js';

/**
 * Show a floating toast notification
 * @param {string} message
 * @param {'info' | 'success' | 'warning' | 'error'} [type='info']
 * @param {number} [duration=4000]
 */
export function showToast(message, type = 'info', duration = 4000) {
    let container = document.getElementById('toast-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'toast-container';
        container.className = 'toast-container';
        container.setAttribute('aria-live', 'polite');
        document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.setAttribute('role', 'alert');

    const icons = {
        info: 'ℹ️',
        success: '✓',
        warning: '⚠️',
        error: '✕',
    };

    const iconSpan = document.createElement('span');
    iconSpan.className = 'toast-icon';
    iconSpan.textContent = icons[type] || 'ℹ️';

    const textSpan = document.createElement('span');
    textSpan.className = 'toast-message';
    textSpan.textContent = message;

    const closeBtn = document.createElement('button');
    closeBtn.className = 'toast-close-btn';
    closeBtn.innerHTML = '&times;';
    closeBtn.setAttribute('aria-label', 'Close');
    closeBtn.addEventListener('click', () => {
        toast.classList.add('fade-out');
        setTimeout(() => toast.remove(), 250);
    });

    toast.appendChild(iconSpan);
    toast.appendChild(textSpan);
    toast.appendChild(closeBtn);
    container.appendChild(toast);

    if (duration > 0) {
        setTimeout(() => {
            if (toast.parentElement) {
                toast.classList.add('fade-out');
                setTimeout(() => toast.remove(), 250);
            }
        }, duration);
    }
}

/**
 * Render a standardized error panel with a Retry button inside a target container
 * @param {HTMLElement | string} containerOrId
 * @param {string | Error} errorOrMsg
 * @param {() => void | Promise<void>} [onRetry]
 */
export function renderErrorPanel(containerOrId, errorOrMsg, onRetry) {
    const container = typeof containerOrId === 'string' ? document.getElementById(containerOrId) : containerOrId;
    if (!container) return;

    const message = errorOrMsg instanceof Error ? errorOrMsg.message : String(errorOrMsg);

    container.innerHTML = '';
    const panel = document.createElement('div');
    panel.className = 'error-panel';

    const icon = document.createElement('div');
    icon.className = 'error-icon';
    icon.textContent = '⚠️';

    const title = document.createElement('h3');
    title.className = 'error-title';
    title.textContent = 'Unable to Load Data';

    const msg = document.createElement('p');
    msg.className = 'error-message';
    msg.textContent = message;

    panel.appendChild(icon);
    panel.appendChild(title);
    panel.appendChild(msg);

    if (typeof onRetry === 'function') {
        const retryBtn = document.createElement('button');
        retryBtn.className = 'btn btn-primary retry-btn';
        retryBtn.textContent = t('action.retry') || 'Retry';
        retryBtn.addEventListener('click', () => {
            showLoading(container);
            Promise.resolve(onRetry()).catch(err => {
                renderErrorPanel(container, err, onRetry);
            });
        });
        panel.appendChild(retryBtn);
    }

    container.appendChild(panel);
}

/**
 * Show a loading spinner inside a target container
 * @param {HTMLElement | string} containerOrId
 * @param {string} [text='Loading...']
 */
export function showLoading(containerOrId, text = 'Loading...') {
    const container = typeof containerOrId === 'string' ? document.getElementById(containerOrId) : containerOrId;
    if (!container) return;

    container.innerHTML = '';
    const wrapper = document.createElement('div');
    wrapper.className = 'loading-state';

    const spinner = document.createElement('div');
    spinner.className = 'spinner';

    const label = document.createElement('p');
    label.className = 'loading-text';
    label.textContent = text;

    wrapper.appendChild(spinner);
    wrapper.appendChild(label);
    container.appendChild(wrapper);
}

/**
 * Hide loading spinner inside a target container
 * @param {HTMLElement | string} containerOrId
 */
export function hideLoading(containerOrId) {
    const container = typeof containerOrId === 'string' ? document.getElementById(containerOrId) : containerOrId;
    if (!container) return;
    const loader = container.querySelector('.loading-state');
    if (loader) {
        loader.remove();
    }
}

/**
 * Display a confirmation dialog modal
 * @param {string} title
 * @param {string} message
 * @param {object} [options]
 * @param {string} [options.confirmText='Confirm']
 * @param {string} [options.cancelText='Cancel']
 * @param {'primary' | 'danger'} [options.variant='primary']
 * @returns {Promise<boolean>}
 */
export function showConfirm(title, message, options = {}) {
    const {
        confirmText = t('action.submit') || 'Confirm',
        cancelText = t('action.cancel') || 'Cancel',
        variant = 'primary',
    } = options;

    return new Promise((resolve) => {
        const backdrop = document.createElement('div');
        backdrop.className = 'modal-backdrop';

        const dialog = document.createElement('div');
        dialog.className = 'modal-dialog';
        dialog.setAttribute('role', 'dialog');
        dialog.setAttribute('aria-modal', 'true');

        const titleEl = document.createElement('h3');
        titleEl.className = 'modal-title';
        titleEl.textContent = title;

        const bodyEl = document.createElement('p');
        bodyEl.className = 'modal-body';
        bodyEl.textContent = message;

        const actionsEl = document.createElement('div');
        actionsEl.className = 'modal-actions';

        const cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'btn btn-secondary';
        cancelBtn.textContent = cancelText;

        const confirmBtn = document.createElement('button');
        confirmBtn.type = 'button';
        confirmBtn.className = `btn btn-${variant}`;
        confirmBtn.textContent = confirmText;

        const cleanup = (confirmed) => {
            document.removeEventListener('keydown', handleKey);
            backdrop.remove();
            resolve(confirmed);
        };

        const handleKey = (e) => {
            if (e.key === 'Escape') cleanup(false);
        };

        cancelBtn.addEventListener('click', () => cleanup(false));
        confirmBtn.addEventListener('click', () => cleanup(true));
        backdrop.addEventListener('click', (e) => {
            if (e.target === backdrop) cleanup(false);
        });

        actionsEl.appendChild(cancelBtn);
        actionsEl.appendChild(confirmBtn);

        dialog.appendChild(titleEl);
        dialog.appendChild(bodyEl);
        dialog.appendChild(actionsEl);

        backdrop.appendChild(dialog);
        document.body.appendChild(backdrop);
        document.addEventListener('keydown', handleKey);
        confirmBtn.focus();
    });
}

// Auto-display any pending flash messages stored during redirects
document.addEventListener('DOMContentLoaded', () => {
    const flash = popFlashMessage();
    if (flash && flash.message) {
        showToast(flash.message, flash.type || 'info');
    }
});
