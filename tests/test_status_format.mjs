// Node.js test suite for format.js and status mappings across all backend statuses
import assert from 'node:assert/strict';
import {
    STATUS_MAP,
    getStatusConfig,
    renderStatusBadge,
    formatDateIST,
    formatDateTimeIST,
    formatCurrencyINR
} from '../app/web/static/js/format.js';
import { t, setLanguage } from '../app/web/static/js/i18n.js';

console.log('--- Running JS Unit Tests for Status Mapping & Formatters ---');

const ALL_BACKEND_STATUSES = [
    // Application Lifecycle Statuses
    'AUTO_APPROVED',
    'APPROVED',
    'OFFICER_REVIEW',
    'MISSING_DOCS',
    'REJECTED',
    'SUBMITTED',
    'DRAFT',

    // Document Verification Statuses
    'VERIFIED',
    'NEEDS_REVIEW',
    'PENDING',
    'SUPERSEDED',

    // Healthcare / Citizen Appointment Statuses
    'BOOKED',
    'CANCELLED',

    // Call Session & Officer Task Statuses
    'COMPLETED',
    'FAILED',
    'ACTIVE',
    'ENDED',
    'DONE',
    'DELIVERED'
];

// 1. Verify every status exists in STATUS_MAP
console.log('1. Verifying STATUS_MAP coverage for all backend statuses...');
for (const status of ALL_BACKEND_STATUSES) {
    const entry = STATUS_MAP[status];
    assert(entry, `Missing status config in STATUS_MAP for: ${status}`);
    assert(typeof entry.class === 'string' && entry.class.length > 0, `Invalid class for ${status}`);
    assert(typeof entry.variant === 'string' && entry.variant.length > 0, `Invalid variant for ${status}`);
    assert(typeof entry.icon === 'string' && entry.icon.length > 0, `Invalid icon for ${status}`);
}
console.log(`✓ All ${ALL_BACKEND_STATUSES.length} backend statuses defined in STATUS_MAP.`);

// 2. Test getStatusConfig & renderStatusBadge
console.log('2. Testing getStatusConfig and renderStatusBadge for each status...');
for (const status of ALL_BACKEND_STATUSES) {
    const config = getStatusConfig(status);
    assert.equal(config.class, STATUS_MAP[status].class);
    assert.equal(config.variant, STATUS_MAP[status].variant);
    assert.equal(config.icon, STATUS_MAP[status].icon);
    assert(config.label && config.label.length > 0, `Missing label for ${status}`);

    const html = renderStatusBadge(status);
    assert(html.includes(config.class), `renderStatusBadge(${status}) missing class`);
    assert(html.includes(config.label), `renderStatusBadge(${status}) missing label`);
    assert(html.includes(config.icon), `renderStatusBadge(${status}) missing icon`);
    assert(html.startsWith('<span class="status-badge'), `renderStatusBadge(${status}) invalid html prefix`);
}
console.log('✓ getStatusConfig & renderStatusBadge validated.');

// 3. Test case insensitivity
console.log('3. Testing case insensitivity and null/undefined handling...');
const lower = getStatusConfig('approved');
assert.equal(lower.class, 'status-approved');
assert.equal(lower.variant, 'success');

const mixed = getStatusConfig('Officer_Review');
assert.equal(mixed.class, 'status-review');

const fallbackUnknown = getStatusConfig('NON_EXISTENT_STATUS');
assert.equal(fallbackUnknown.class, 'status-default');
assert.equal(fallbackUnknown.variant, 'secondary');
assert.equal(fallbackUnknown.label, 'NON EXISTENT STATUS');

const fallbackNull = getStatusConfig(null);
assert.equal(fallbackNull.class, 'status-default');
assert.equal(fallbackNull.variant, 'secondary');
console.log('✓ Case insensitivity & fallback configs validated.');

// 4. Test multilingual labels (EN, HI, KN)
console.log('4. Testing multilingual status translations in en, hi, kn...');
const testLangStatus = (lang, status, expectedSubstr) => {
    setLanguage(lang);
    const label = t(`status.${status}`);
    assert(label && label !== `status.${status}`, `Missing ${lang} translation for status.${status}`);
    assert(label.includes(expectedSubstr), `Unexpected ${lang} translation for ${status}: ${label}`);
};

testLangStatus('en', 'APPROVED', 'Approved');
testLangStatus('en', 'OFFICER_REVIEW', 'Officer Review');
testLangStatus('en', 'MISSING_DOCS', 'Missing Documents');

testLangStatus('hi', 'APPROVED', 'स्वीकृत');
testLangStatus('hi', 'OFFICER_REVIEW', 'अधिकारी');
testLangStatus('hi', 'MISSING_DOCS', 'दस्तावेज़');

testLangStatus('kn', 'APPROVED', 'ಅನುಮೋದಿತ');
testLangStatus('kn', 'OFFICER_REVIEW', 'ಅಧಿಕಾರಿ');
testLangStatus('kn', 'MISSING_DOCS', 'ದಾಖಲೆಗಳು');
setLanguage('en');
console.log('✓ Multilingual translations verified.');

// 5. Test Date & Currency formatting
console.log('5. Testing date, datetime and currency formatting...');
const iso = '2026-11-28T05:30:00Z'; // 11:00 AM IST
const dateStr = formatDateIST(iso);
assert(dateStr.includes('2026'), `formatDateIST failed: ${dateStr}`);
assert(dateStr.includes('Nov'), `formatDateIST failed: ${dateStr}`);

const dateTimeStr = formatDateTimeIST(iso);
assert(dateTimeStr.includes('2026'), `formatDateTimeIST failed: ${dateTimeStr}`);
assert(dateTimeStr.includes('11:00') || dateTimeStr.includes('11'), `formatDateTimeIST failed: ${dateTimeStr}`);

assert.equal(formatDateIST(null), '—');
assert.equal(formatDateTimeIST(null), '—');

const formattedCurrency = formatCurrencyINR(250000);
assert(formattedCurrency.includes('2,50,000') || formattedCurrency.includes('250,000'), `formatCurrencyINR failed: ${formattedCurrency}`);
assert.equal(formatCurrencyINR(null), '—');
console.log('✓ Date & Currency formatting verified.');

console.log('--- ALL JS UNIT TESTS PASSED SUCCESSFULLY! ---');
