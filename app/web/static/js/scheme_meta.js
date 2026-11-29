// JANASEVA AI - Shared Localized Scheme Metadata Module
import { getLanguage } from './i18n.js';

let _metaCache = null;
let _metaPromise = null;

/**
 * Load scheme metadata from /assets/data/scheme_meta.json (fetched once and cached)
 * @returns {Promise<Record<string, any>>}
 */
export async function loadSchemeMeta() {
    if (_metaCache) return _metaCache;
    if (_metaPromise) return _metaPromise;

    _metaPromise = (async () => {
        try {
            const res = await fetch('/assets/data/scheme_meta.json');
            if (res.ok) {
                _metaCache = await res.json();
            } else {
                _metaCache = {};
            }
        } catch {
            _metaCache = {};
        }
        return _metaCache;
    })();

    return _metaPromise;
}

/**
 * Get raw metadata for a given scheme code
 * @param {string} code
 * @returns {any}
 */
export function getMeta(code) {
    if (!_metaCache) return null;
    return _metaCache[code] || null;
}

/**
 * Helper to get code and backend name whether scheme is an object or string
 */
function parseSchemeArg(scheme) {
    if (!scheme) return { code: '', backendName: '' };
    if (typeof scheme === 'string') {
        return { code: scheme, backendName: '' };
    }
    return {
        code: scheme.code || '',
        backendName: scheme.name || scheme.title || ''
    };
}

/**
 * Get localized scheme title with fallbacks:
 * meta[lang] -> meta['en'] -> backend name -> code
 * @param {object|string} scheme
 * @param {string} [lang]
 * @returns {string}
 */
export function schemeTitle(scheme, lang) {
    const activeLang = lang || getLanguage();
    const { code, backendName } = parseSchemeArg(scheme);
    const meta = getMeta(code);

    if (meta?.title) {
        if (meta.title[activeLang]) return meta.title[activeLang];
        if (meta.title.en) return meta.title.en;
    }
    if (backendName) return backendName;
    return code;
}

/**
 * Get localized scheme description with fallbacks:
 * meta[lang] -> meta['en'] -> backend description -> default text
 * @param {object|string} scheme
 * @param {string} [lang]
 * @returns {string}
 */
export function schemeDescription(scheme, lang) {
    const activeLang = lang || getLanguage();
    const { code } = parseSchemeArg(scheme);
    const meta = getMeta(code);

    if (meta?.short_description) {
        if (meta.short_description[activeLang]) return meta.short_description[activeLang];
        if (meta.short_description.en) return meta.short_description.en;
    }
    if (meta?.description) {
        if (meta.description[activeLang]) return meta.description[activeLang];
        if (meta.description.en) return meta.description.en;
    }
    if (typeof scheme === 'object' && scheme?.description) {
        return scheme.description;
    }
    return '';
}

/**
 * Get localized scheme benefits with fallbacks:
 * meta[lang] -> meta['en'] -> backend benefits -> ''
 * @param {object|string} scheme
 * @param {string} [lang]
 * @returns {string}
 */
export function schemeBenefits(scheme, lang) {
    const activeLang = lang || getLanguage();
    const { code } = parseSchemeArg(scheme);
    const meta = getMeta(code);

    if (meta?.benefits) {
        if (meta.benefits[activeLang]) return meta.benefits[activeLang];
        if (meta.benefits.en) return meta.benefits.en;
    }
    if (typeof scheme === 'object' && scheme?.benefits) {
        return scheme.benefits;
    }
    return '';
}

/**
 * Get localized scheme category with fallbacks:
 * meta[lang] -> meta['en'] -> domain -> 'Welfare'
 * @param {object|string} scheme
 * @param {string} [lang]
 * @returns {string}
 */
export function schemeCategory(scheme, lang) {
    const activeLang = lang || getLanguage();
    const { code } = parseSchemeArg(scheme);
    const meta = getMeta(code);

    if (meta?.category) {
        if (meta.category[activeLang]) return meta.category[activeLang];
        if (meta.category.en) return meta.category.en;
    }
    if (typeof scheme === 'object' && scheme?.domain) {
        return scheme.domain;
    }
    return 'Welfare';
}
