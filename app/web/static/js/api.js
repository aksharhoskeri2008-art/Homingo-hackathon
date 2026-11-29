// JANASEVA AI - Core API Client Module

const SESSION_KEY = 'govai.session';
const SESSION_FLASH_KEY = 'govai.flash_message';

/**
 * Retrieve active session data from sessionStorage
 * @returns {{ role: string, token: string, citizen_id?: number, name?: string, lang?: string, exp?: string } | null}
 */
export function getSession() {
    try {
        const raw = sessionStorage.getItem(SESSION_KEY);
        if (!raw) return null;
        return JSON.parse(raw);
    } catch {
        return null;
    }
}

/**
 * Save active session to sessionStorage
 * @param {object} session
 */
export function setSession(session) {
    if (!session) {
        sessionStorage.removeItem(SESSION_KEY);
    } else {
        sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
    }
}

/**
 * Clear active session
 */
export function clearSession() {
    sessionStorage.removeItem(SESSION_KEY);
}

/**
 * Generate a random UUIDv4 string for idempotency keys
 * @returns {string}
 */
export function idempotencyKey() {
    if (typeof crypto !== 'undefined' && crypto.randomUUID) {
        return crypto.randomUUID();
    }
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
        const r = (Math.random() * 16) | 0;
        const v = c === 'x' ? r : (r & 0x3) | 0x8;
        return v.toString(16);
    });
}

/**
 * Safely escape HTML characters
 * @param {unknown} val
 * @returns {string}
 */
export function escapeHTML(val) {
    if (val === null || val === undefined) return '';
    return String(val)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

/**
 * Tagged template literal for safely escaping interpolated values in HTML strings
 */
export function safeHTML(strings, ...values) {
    let result = '';
    for (let i = 0; i < strings.length; i++) {
        result += strings[i];
        if (i < values.length) {
            result += escapeHTML(values[i]);
        }
    }
    return result;
}

/**
 * Set textContent on a DOM element safely
 * @param {HTMLElement | string} elOrId
 * @param {unknown} text
 */
export function safeSetText(elOrId, text) {
    const el = typeof elOrId === 'string' ? document.getElementById(elOrId) : elOrId;
    if (el) {
        el.textContent = text === null || text === undefined ? '' : String(text);
    }
}

/**
 * Flash message helper for cross-page redirects
 */
export function setFlashMessage(msg, type = 'info') {
    try {
        sessionStorage.setItem(SESSION_FLASH_KEY, JSON.stringify({ message: msg, type }));
    } catch {
        // ignore
    }
}

export function popFlashMessage() {
    try {
        const raw = sessionStorage.getItem(SESSION_FLASH_KEY);
        if (raw) {
            sessionStorage.removeItem(SESSION_FLASH_KEY);
            return JSON.parse(raw);
        }
    } catch {
        // ignore
    }
    return null;
}

/**
 * Standard fetch wrapper for all /api/v1 calls
 * @param {string} path - URL path (e.g. '/api/v1/schemes')
 * @param {object} options
 * @param {string} [options.method='GET']
 * @param {object} [options.body]
 * @param {FormData} [options.formData]
 * @param {'citizen' | 'officer'} [options.role]
 * @param {string} [options.idempotencyKey]
 * @param {Record<string, string>} [options.headers]
 */
export async function apiFetch(path, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const headers = { ...(options.headers || {}) };

    const session = getSession();
    const role = options.role || (session ? session.role : null);

    if (session && session.token) {
        if (role === 'officer' || session.role === 'officer') {
            headers['X-Officer-Token'] = session.token;
        } else {
            headers['X-Citizen-Token'] = session.token;
        }
    }

    if (options.idempotencyKey) {
        headers['Idempotency-Key'] = options.idempotencyKey;
    }

    let requestBody = undefined;
    if (options.formData) {
        requestBody = options.formData;
        // Do not set Content-Type so browser sets boundary multipart/form-data
    } else if (options.body !== undefined) {
        headers['Content-Type'] = 'application/json';
        requestBody = typeof options.body === 'string' ? options.body : JSON.stringify(options.body);
    }

    let response;
    try {
        response = await fetch(path, {
            method,
            headers,
            body: requestBody,
        });
    } catch (netErr) {
        const error = new Error('Network error. Please check your internet connection.');
        error.status = 0;
        throw error;
    }

    if (response.status === 401) {
        const wasOfficer = role === 'officer' || (session && session.role === 'officer');
        clearSession();
        setFlashMessage('Your session has expired. Please log in again.', 'warning');
        const redirectPath = wasOfficer ? '/officer/login' : '/login';
        if (window.location.pathname !== redirectPath) {
            window.location.href = redirectPath;
        }
        const error = new Error('Session expired. Please log in again.');
        error.status = 401;
        throw error;
    }

    if (response.status === 429) {
        const retryAfter = response.headers.get('Retry-After');
        let errMsg = 'Too many requests.';
        if (retryAfter) {
            errMsg = `Rate limit reached. Please wait ${retryAfter} seconds before trying again.`;
        }
        try {
            const errBody = await response.json();
            if (errBody?.error?.message) {
                errMsg = errBody.error.message;
            } else if (typeof errBody?.detail === 'string') {
                errMsg = errBody.detail;
            }
        } catch {
            // body not JSON
        }
        const error = new Error(errMsg);
        error.status = 429;
        error.retryAfter = retryAfter ? parseInt(retryAfter, 10) : undefined;
        throw error;
    }

    if (!response.ok) {
        let errMessage = `Request failed (${response.status} ${response.statusText})`;
        let errCode = undefined;
        let errDetails = undefined;
        let requestId = undefined;

        try {
            const errorData = await response.json();
            if (errorData?.error) {
                errMessage = errorData.error.message || errMessage;
                errCode = errorData.error.code;
                errDetails = errorData.error.details;
                requestId = errorData.error.request_id;
            } else if (errorData?.detail) {
                if (typeof errorData.detail === 'string') {
                    errMessage = errorData.detail;
                } else if (Array.isArray(errorData.detail)) {
                    // FastAPI 422 validation errors array
                    errMessage = errorData.detail.map(d => `${d.loc?.slice(1).join('.') || 'field'}: ${d.msg}`).join(', ');
                    errDetails = errorData.detail;
                } else {
                    errMessage = JSON.stringify(errorData.detail);
                }
            }
        } catch {
            // body not JSON
        }

        const error = new Error(errMessage);
        error.status = response.status;
        error.code = errCode;
        error.details = errDetails;
        error.requestId = requestId;
        throw error;
    }

    if (response.status === 204) {
        return null;
    }

    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
        return await response.json();
    }
    return await response.text();
}
