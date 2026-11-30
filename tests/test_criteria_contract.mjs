// Contract tests for criteria formatting, notifications, and healthcare slots
import assert from 'node:assert/strict';
import {
    formatCriterionExpected,
    formatCriterionActual,
    resolveCriterionSource,
    formatDocType,
} from '../app/web/static/js/format.js';
import { t, setLanguage } from '../app/web/static/js/i18n.js';

console.log('--- Running JS Contract Tests for Criteria, Notifications & Healthcare Slots ---');

// Mock vault documents
const sampleVaultDocs = [
    { id: 1, doc_type: 'aadhaar', status: 'VERIFIED' },
    { id: 2, doc_type: 'income', status: 'VERIFIED' },
    { id: 3, doc_type: 'shop_lease', status: 'VERIFIED' },
    { id: 4, doc_type: 'marksheet', status: 'VERIFIED' },
];

// Realistic criteria payloads from rule engine
const sampleCriteria = [
    {
        field: 'annual_income',
        expected: 'lte 150000',
        actual: 120000,
        passed: true,
        reason: 'Annual family income must be under the BPL ceiling of Rs 1,50,000',
        source_doc_id: 2,
    },
    {
        field: 'age',
        expected: 'gte 60',
        actual: 65,
        passed: true,
        reason: 'Applicant must be a senior citizen aged 60 years or above',
        source_doc_id: 1,
    },
    {
        field: 'state',
        expected: 'eq Karnataka',
        actual: 'Karnataka',
        passed: true,
        reason: 'Applicant must reside in Karnataka',
        source_doc_id: 1,
    },
    {
        field: 'commercial_zone',
        expected: 'eq True',
        actual: true,
        passed: true,
        reason: 'Establishment must be located in a commercial zone',
        source: 'self_declared',
    },
    {
        field: 'employee_count',
        expected: 'lte 50',
        actual: 12,
        passed: true,
        reason: 'Establishment must have at most 50 employees',
        source: 'self_declared',
    },
    {
        field: 'area_sqft',
        expected: 'lte 2000',
        actual: 450,
        passed: true,
        reason: 'Shop carpet area must not exceed 2,000 sq ft for MSME retail category',
        source_doc_id: 3,
    },
    {
        field: 'percentage',
        expected: 'gte 75.0',
        actual: 82.5,
        passed: true,
        reason: 'Minimum 75% marks required in qualifying examination',
        source_doc_id: 4,
    },
    {
        field: 'annual_income',
        expected: 'lte 200000',
        actual: 180000,
        passed: true,
        reason: 'Annual family income must not exceed Rs 2,00,000',
        source_doc_id: 2,
        source_document: {
            id: 2,
            doc_type: 'income',
            confidence: 0.95,
            warnings: [],
            internal_flags: {},
        },
    },
    // Null actual value case (API returns null when document is missing)
    {
        field: 'annual_income',
        expected: 'lte 150000',
        actual: null,
        passed: false,
        reason: 'annual_income is missing from verified records: Annual family income must be under the BPL ceiling of Rs 1,50,000',
        source_doc_id: null,
    },
];

function assertNoArtifacts(text, allowNullNA = false) {
    assert(!text.includes('undefined'), `Output contains 'undefined': "${text}"`);
    assert(!text.includes('NaN'), `Output contains 'NaN': "${text}"`);
    if (!allowNullNA) {
        assert(!text.includes('N/A'), `Output contains unexpected 'N/A': "${text}"`);
    }
    assert(!text.includes('null'), `Output contains 'null': "${text}"`);
}

// 1. Test formatCriterionExpected across operators and fields
console.log('1. Testing formatCriterionExpected...');
assert.equal(formatCriterionExpected('lte 150000', 'annual_income'), 'at most 1,50,000');
assert.equal(formatCriterionExpected('gte 60', 'age'), 'at least 60');
assert.equal(formatCriterionExpected('eq Karnataka', 'state'), 'must be Karnataka');
assert.equal(formatCriterionExpected('eq True', 'commercial_zone'), 'must be Yes');
assert.equal(formatCriterionExpected('lte 50', 'employee_count'), 'at most 50');
assert.equal(formatCriterionExpected('gte 75.0', 'percentage'), 'at least 75%');
assert.equal(formatCriterionExpected("in ['commercial', 'industrial']", 'zone'), 'one of commercial, industrial');

for (const c of sampleCriteria) {
    const exp = formatCriterionExpected(c.expected, c.field);
    assert(exp && exp.trim().length > 0, `Expected value blank for field ${c.field}`);
    assertNoArtifacts(exp, false);
}
console.log('✓ formatCriterionExpected tests passed.');

// 2. Test formatCriterionActual across fields
console.log('2. Testing formatCriterionActual...');
assert.equal(formatCriterionActual(120000, 'annual_income'), '₹1,20,000');
assert.equal(formatCriterionActual(65, 'age'), '65');
assert.equal(formatCriterionActual('Karnataka', 'state'), 'Karnataka');
assert.equal(formatCriterionActual(true, 'commercial_zone'), 'Yes');
assert.equal(formatCriterionActual(false, 'commercial_zone'), 'No');
assert.equal(formatCriterionActual('true', 'commercial_zone'), 'Yes');
assert.equal(formatCriterionActual('false', 'commercial_zone'), 'No');
assert.equal(formatCriterionActual(12, 'employee_count'), '12');
assert.equal(formatCriterionActual(82.5, 'percentage'), '82.5%');
assert.equal(formatCriterionActual(null, 'annual_income'), 'N/A');

for (const c of sampleCriteria) {
    const act = formatCriterionActual(c.actual, c.field);
    assert(act && act.trim().length > 0, `Actual value blank for field ${c.field}`);
    const isNullActual = c.actual === null || c.actual === undefined;
    assertNoArtifacts(act, isNullActual);
}
console.log('✓ formatCriterionActual tests passed.');

// 3. Test resolveCriterionSource
console.log('3. Testing resolveCriterionSource...');
assert.equal(resolveCriterionSource({ source: 'self_declared' }, sampleVaultDocs), 'Self-declared');
assert.equal(resolveCriterionSource({ source_doc_id: 2 }, sampleVaultDocs), 'Income Certificate');
assert.equal(resolveCriterionSource({ source_doc_id: 1 }, sampleVaultDocs), 'Aadhaar Card');
assert.equal(resolveCriterionSource({ source_doc_id: 3 }, sampleVaultDocs), 'Shop Lease / Rent Agreement');
assert.equal(resolveCriterionSource({ source_doc_id: 999 }, sampleVaultDocs), 'Document #999');
assert.equal(
    resolveCriterionSource(
        { source_document: { id: 2, doc_type: 'income' } },
        sampleVaultDocs,
        true
    ),
    'Income Certificate'
);
console.log('✓ resolveCriterionSource tests passed.');

// 4. Test simulated UI fragments (scheme_detail, shop, officer_review_detail)
console.log('4. Testing simulated UI row fragments rendering...');
for (const c of sampleCriteria) {
    const reqStr = formatCriterionExpected(c.expected, c.field);
    const actStr = formatCriterionActual(c.actual, c.field);
    const sourceStr = resolveCriterionSource(c, sampleVaultDocs, Boolean(c.source_document));

    // Fragment representation:
    const fragment = `Requirement: ${reqStr} • Actual: ${actStr} • Source: ${sourceStr} • Reason: ${c.reason}`;
    assert(reqStr.length > 0, 'Requirement string must not be empty');
    assert(actStr.length > 0, 'Actual string must not be empty');
    assert(sourceStr.length > 0, 'Source string must not be empty');

    const isNullActual = c.actual === null || c.actual === undefined;
    assertNoArtifacts(fragment, isNullActual);
}
console.log('✓ Simulated UI criteria fragments validated.');

// 5. Test Notifications heading derivation
console.log('5. Testing notification heading derivation and body...');
const sampleNotifications = [
    {
        id: 1,
        type: 'APPOINTMENT_BOOKED',
        message: 'Your healthcare appointment has been confirmed for General Medicine.',
        created_at: '2026-11-30T10:00:00Z',
        read_at: null,
    },
    {
        id: 2,
        type: 'APPOINTMENT_CANCELLED',
        message: 'Your appointment has been cancelled.',
        created_at: '2026-11-30T10:30:00Z',
        read_at: '2026-11-30T10:35:00Z',
    },
    {
        id: 3,
        type: 'DOCUMENTS_REQUESTED',
        message: 'Please upload income certificate.',
        created_at: '2026-11-30T11:00:00Z',
        read_at: null,
    },
    {
        id: 4,
        type: 'CUSTOM_ALERT_TYPE',
        message: 'Custom system notice message.',
        created_at: '2026-11-30T11:30:00Z',
        read_at: null,
    },
];

function getNotificationHeading(type) {
    if (!type) return t('notif.title_default');
    const key = `notif.type.${type.toUpperCase()}`;
    const translated = t(key);
    if (translated && translated !== key) return translated;
    return type.replace(/_/g, ' ').replace(/\b\w/g, ch => ch.toUpperCase());
}

for (const lang of ['en', 'hi', 'kn']) {
    setLanguage(lang);
    for (const n of sampleNotifications) {
        const heading = getNotificationHeading(n.type);
        const body = n.message;
        assert(heading && heading.trim().length > 0, `Heading blank for ${n.type} in ${lang}`);
        assert(body && body.trim().length > 0, `Body blank for ${n.type}`);
        assertNoArtifacts(heading, false);
        assertNoArtifacts(body, false);
    }
}
setLanguage('en');
console.log('✓ Notification headings & bodies validated in en, hi, kn.');

// 6. Test Healthcare slot available_capacity
console.log('6. Testing healthcare slot available_capacity computation...');
const sampleSlots = [
    { id: 1, specialty: 'general_medicine', capacity: 10, booked: 4, available_capacity: 6 },
    { id: 2, specialty: 'pediatrics', capacity: 8, booked: 3 }, // fallback to capacity - booked
    { id: 3, specialty: 'dental', capacity: 5, booked: 5, available_capacity: 0 },
];

for (const slot of sampleSlots) {
    const availCount = typeof slot.available_capacity === 'number'
        ? slot.available_capacity
        : ((slot.capacity ?? 0) - (slot.booked ?? 0));
    assert(typeof availCount === 'number' && !isNaN(availCount), `availCount is invalid: ${availCount}`);
    const slotText = `${slot.specialty} • ${availCount} open`;
    assertNoArtifacts(slotText, false);
}
console.log('✓ Healthcare slot capacity calculation validated.');

console.log('--- ALL JS CONTRACT TESTS PASSED SUCCESSFULLY! ---');
