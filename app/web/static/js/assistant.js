// JANASEVA AI - Citizen AI Assistant & Real-Time Voice WebSocket Client
import { apiFetch, getSession, idempotencyKey } from './api.js';
import { getLanguage, setLanguage } from './i18n.js';

const ASSIST_SESSION_KEY = 'govai.assist_session_id';
const VOICE_SESSION_KEY = 'govai.voice_session_id';

// State
let assistSessionId = null;
let currentVoiceSessionId = null;
let voiceSocket = null;
let audioCtx = null;
let micStream = null;
let pcmWorkletNode = null;
let isVoiceAuthenticated = false;
let isMicMuted = false;
let hasReconnectedOnce = false;
let isIntentionalClose = false;

// Audio playback queue
let audioPlaybackQueue = [];
let isPlayingAudioChunk = false;
let activeSourceNode = null;

// Localized Yes / No mappings
const YES_NO_MAP = {
    en: { yes: 'yes', no: 'no', yesLabel: 'Yes', noLabel: 'No' },
    hi: { yes: 'हाँ', no: 'नहीं', yesLabel: 'हाँ', noLabel: 'नहीं' },
    kn: { yes: 'ಹೌದು', no: 'ಇಲ್ಲ', yesLabel: 'ಹೌದು', noLabel: 'ಇಲ್ಲ' },
};

function getOrCreateAssistSessionId() {
    try {
        let sid = sessionStorage.getItem(ASSIST_SESSION_KEY);
        if (!sid) {
            sid = idempotencyKey();
            sessionStorage.setItem(ASSIST_SESSION_KEY, sid);
        }
        return sid;
    } catch {
        return idempotencyKey();
    }
}

function getOrCreateVoiceSessionId() {
    try {
        let sid = sessionStorage.getItem(VOICE_SESSION_KEY);
        if (!sid) {
            sid = idempotencyKey();
            sessionStorage.setItem(VOICE_SESSION_KEY, sid);
        }
        return sid;
    } catch {
        return idempotencyKey();
    }
}

// ---------------------------------------------------------------------------
// Base64 & Audio Utilities
// ---------------------------------------------------------------------------

function base64ToArrayBuffer(base64) {
    const binary = window.atob(base64);
    const len = binary.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) {
        bytes[i] = binary.charCodeAt(i);
    }
    return bytes.buffer;
}

function clearAudioQueue() {
    if (activeSourceNode) {
        try {
            activeSourceNode.stop();
        } catch {
            // ignore
        }
        activeSourceNode = null;
    }
    audioPlaybackQueue = [];
    isPlayingAudioChunk = false;
    updateVisualizerState('idle');
}

async function enqueueAndPlayAudioChunk(base64Wav) {
    if (!audioCtx) return;
    try {
        const rawBuffer = base64ToArrayBuffer(base64Wav);
        const decodedBuffer = await audioCtx.decodeAudioData(rawBuffer.slice(0));
        audioPlaybackQueue.push(decodedBuffer);
        if (!isPlayingAudioChunk) {
            playNextAudioChunk();
        }
    } catch {
        // ignore audio decode failure
    }
}

function playNextAudioChunk() {
    if (audioPlaybackQueue.length === 0) {
        isPlayingAudioChunk = false;
        activeSourceNode = null;
        updateVisualizerState('idle');
        return;
    }

    isPlayingAudioChunk = true;
    const nextBuffer = audioPlaybackQueue.shift();
    activeSourceNode = audioCtx.createBufferSource();
    activeSourceNode.buffer = nextBuffer;
    activeSourceNode.connect(audioCtx.destination);
    updateVisualizerState('speaking');

    activeSourceNode.onended = () => {
        activeSourceNode = null;
        playNextAudioChunk();
    };
    activeSourceNode.start(0);
}

// ---------------------------------------------------------------------------
// Voice Visualizer & Status Helpers
// ---------------------------------------------------------------------------

function updateVisualizerState(state) {
    const container = document.querySelector('.voice-visualizer-container');
    const label = document.getElementById('voiceActivityLabel');
    const statusDot = document.getElementById('voiceStatusDot');
    if (!container || !label) return;

    container.classList.remove('listening', 'speaking');

    if (state === 'listening') {
        container.classList.add('listening');
        label.textContent = 'Listening to your voice...';
        if (statusDot) statusDot.className = 'status-indicator-dot active';
    } else if (state === 'speaking') {
        container.classList.add('speaking');
        label.textContent = 'Assistant speaking...';
        if (statusDot) statusDot.className = 'status-indicator-dot speaking';
    } else {
        label.textContent = 'Ready to listen';
        if (statusDot) statusDot.className = 'status-indicator-dot active';
    }
}

function setVoiceStatus(message, type = 'normal') {
    const statusText = document.getElementById('voiceStatusText');
    const statusDot = document.getElementById('voiceStatusDot');
    if (statusText) statusText.textContent = message;
    if (statusDot) {
        if (type === 'error') statusDot.className = 'status-indicator-dot error';
        else if (type === 'active') statusDot.className = 'status-indicator-dot active';
        else if (type === 'speaking') statusDot.className = 'status-indicator-dot speaking';
        else statusDot.className = 'status-indicator-dot';
    }
}

function showVoiceAlert(message) {
    const alertBanner = document.getElementById('voiceAlertBanner');
    if (!alertBanner) return;
    alertBanner.textContent = message;
    alertBanner.style.display = 'block';
}

function hideVoiceAlert() {
    const alertBanner = document.getElementById('voiceAlertBanner');
    if (alertBanner) alertBanner.style.display = 'none';
}

// ---------------------------------------------------------------------------
// Real-Time Voice WebSocket Management
// ---------------------------------------------------------------------------

async function startVoiceCall() {
    const session = getSession();
    if (!session || session.role !== 'citizen') {
        window.location.href = '/login';
        return;
    }

    // Hide chat drawer if open and show voice overlay
    const drawer = document.getElementById('assistantDrawer');
    if (drawer) drawer.style.display = 'none';

    const overlay = document.getElementById('voicePanelOverlay');
    if (overlay) overlay.style.display = 'flex';

    hideVoiceAlert();
    setVoiceStatus('Initializing audio context...', 'normal');

    // 1. AudioContext
    try {
        const AudioContextClass = window.AudioContext || window.webkitAudioContext;
        if (!audioCtx) {
            audioCtx = new AudioContextClass();
        }
        if (audioCtx.state === 'suspended') {
            await audioCtx.resume();
        }
    } catch {
        showVoiceAlert('Audio initialization failed. Please use text chat.');
        return;
    }

    // 2. Microphone access
    try {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            throw new Error('getUserMedia not supported');
        }
        micStream = await navigator.mediaDevices.getUserMedia({
            audio: {
                echoCancellation: true,
                noiseSuppression: true,
                autoGainControl: true,
            },
        });
    } catch {
        setVoiceStatus('Microphone access denied', 'error');
        showVoiceAlert('Microphone access was denied or is unavailable. Please check permissions or use "Type instead".');
        return;
    }

    // 3. AudioWorklet for 16 kHz 16-bit mono PCM (20 ms frames)
    try {
        await audioCtx.audioWorklet.addModule('/assets/js/pcm-worklet.js');
        const source = audioCtx.createMediaStreamSource(micStream);
        pcmWorkletNode = new AudioWorkletNode(audioCtx, 'pcm-worklet-processor');
        source.connect(pcmWorkletNode);

        pcmWorkletNode.port.onmessage = (event) => {
            if (isMicMuted) return;
            if (voiceSocket && voiceSocket.readyState === WebSocket.OPEN && isVoiceAuthenticated) {
                // event.data is the 640-byte binary ArrayBuffer
                voiceSocket.send(event.data);
            }
        };
    } catch {
        showVoiceAlert('Failed to start voice processor. Please try again or type instead.');
        return;
    }

    // 4. WebSocket connection
    isIntentionalClose = false;
    hasReconnectedOnce = false;
    connectVoiceWebSocket(false);
}

function connectVoiceWebSocket(isReconnection = false) {
    const session = getSession();
    if (!session || !session.token) return;

    if (!isReconnection) {
        currentVoiceSessionId = getOrCreateVoiceSessionId();
    }

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/api/v1/voice/ws`;

    setVoiceStatus(isReconnection ? 'Reconnecting to voice...' : 'Connecting to voice channel...', 'normal');

    try {
        voiceSocket = new WebSocket(wsUrl);
    } catch {
        setVoiceStatus('Connection failed', 'error');
        showVoiceAlert('Could not connect to voice service. Please type instead.');
        return;
    }

    voiceSocket.binaryType = 'arraybuffer';

    voiceSocket.onopen = () => {
        setVoiceStatus('Authenticating...', 'normal');
        // Send Auth Frame as the first message (never in URL)
        const authPayload = {
            type: 'auth',
            token: session.token,
            lang: getLanguage(),
            session_id: currentVoiceSessionId,
        };
        voiceSocket.send(JSON.stringify(authPayload));
    };

    voiceSocket.onmessage = (event) => {
        if (typeof event.data !== 'string') return;
        try {
            const data = JSON.parse(event.data);
            handleVoiceServerEvent(data);
        } catch {
            // ignore malformed frame
        }
    };

    voiceSocket.onerror = () => {
        setVoiceStatus('Voice connection error', 'error');
    };

    voiceSocket.onclose = (event) => {
        isVoiceAuthenticated = false;
        clearAudioQueue();

        if (event.code === 4401) {
            setVoiceStatus('Session expired', 'error');
            showVoiceAlert('Authentication expired. Please log in again to continue.');
            return;
        }

        if (event.code === 4409) {
            setVoiceStatus('Session opened elsewhere', 'error');
            showVoiceAlert('Voice session was opened in another browser tab or device.');
            return;
        }

        if (!isIntentionalClose && !hasReconnectedOnce && currentVoiceSessionId) {
            hasReconnectedOnce = true;
            setVoiceStatus('Connection dropped. Reconnecting...', 'normal');
            setTimeout(() => {
                connectVoiceWebSocket(true);
            }, 1000);
            return;
        }

        if (!isIntentionalClose) {
            setVoiceStatus('Call disconnected', 'normal');
            showVoiceAlert('Voice session ended. You may restart or use "Type instead".');
        }
    };
}

function handleVoiceServerEvent(data) {
    const userWrap = document.getElementById('voiceUserTranscriptWrap');
    const userEl = document.getElementById('voiceUserTranscript');
    const assistEl = document.getElementById('voiceAssistantText');
    const appCardSlot = document.getElementById('voiceAppCardContainer');
    const docNoticeSlot = document.getElementById('voiceDocVerifiedNotice');

    switch (data.type) {
        case 'ready':
            isVoiceAuthenticated = true;
            if (data.session_id) {
                currentVoiceSessionId = data.session_id;
                try {
                    sessionStorage.setItem(VOICE_SESSION_KEY, data.session_id);
                } catch {}
            }
            setVoiceStatus('Connected & Listening', 'active');
            updateVisualizerState('idle');
            break;

        case 'vad_speech_start':
            updateVisualizerState('listening');
            break;

        case 'vad_speech_end':
            updateVisualizerState('idle');
            setVoiceStatus('Processing your speech...', 'active');
            break;

        case 'transcript':
            if (userWrap && userEl) {
                userEl.textContent = data.text || '';
                userWrap.style.display = 'flex';
            }
            break;

        case 'assistant_text':
            if (assistEl) {
                if (data.sentence_index === 0) {
                    assistEl.textContent = data.text || '';
                } else {
                    assistEl.textContent = `${assistEl.textContent} ${data.text || ''}`.trim();
                }
            }
            break;

        case 'audio_chunk':
            if (data.base64) {
                enqueueAndPlayAudioChunk(data.base64);
            }
            break;

        case 'interrupted':
            // Immediate barge-in: stop audio and clear playback queue
            clearAudioQueue();
            updateVisualizerState('listening');
            break;

        case 'application_submitted':
            if (appCardSlot && data.ref_no) {
                appCardSlot.innerHTML = '';
                const card = document.createElement('div');
                card.className = 'chat-card';
                const title = document.createElement('span');
                title.className = 'chat-card-title';
                title.textContent = 'Application Submitted Successfully! 🎉';
                const refP = document.createElement('p');
                refP.style.margin = '0 0 0.5rem 0';
                refP.textContent = `Reference Number: ${data.ref_no}`;
                const trackLink = document.createElement('a');
                trackLink.href = `/applications/${encodeURIComponent(data.ref_no)}`;
                trackLink.className = 'btn btn-primary btn-sm';
                trackLink.textContent = 'Track Application';
                card.appendChild(title);
                card.appendChild(refP);
                card.appendChild(trackLink);
                appCardSlot.appendChild(card);
                appCardSlot.style.display = 'block';
            }
            break;

        case 'document_verified':
            if (docNoticeSlot) {
                docNoticeSlot.innerHTML = '';
                const notice = document.createElement('div');
                notice.className = 'chat-card';
                notice.style.borderLeftColor = data.status === 'VERIFIED' ? '#16a34a' : '#f59e0b';
                const title = document.createElement('span');
                title.className = 'chat-card-title';
                title.textContent = `Document Verification: ${(data.doc_type || 'Document').toUpperCase()}`;
                const statusP = document.createElement('p');
                statusP.style.margin = '0';
                statusP.textContent = `Status: ${data.status || 'PENDING'}`;
                notice.appendChild(title);
                notice.appendChild(statusP);
                docNoticeSlot.appendChild(notice);
                docNoticeSlot.style.display = 'block';
            }
            break;

        case 'turn_complete':
            setVoiceStatus('Ready', 'active');
            break;

        case 'error':
            handleVoiceErrorMessage(data);
            break;

        default:
            break;
    }
}

function handleVoiceErrorMessage(data) {
    let msg = data.message || 'An error occurred during voice conversation.';
    if (data.code === 'AUTH_FAILED') {
        msg = 'Authentication failed. Please sign in again.';
    } else if (data.code === 'STT_FAILED') {
        msg = 'Could not understand audio clearly. Please try speaking again.';
    } else if (data.code === 'SUPERSEDED') {
        msg = 'Voice session was superseded by another active session.';
    } else if (data.code === 'RATE_LIMIT_EXCEEDED') {
        msg = 'Rate limit reached. Please wait a moment before speaking again.';
    }
    showVoiceAlert(msg);
    setVoiceStatus(data.code || 'Error', 'error');
}

function endVoiceCall() {
    isIntentionalClose = true;
    if (voiceSocket) {
        try {
            voiceSocket.close(1000, 'User ended call');
        } catch {}
        voiceSocket = null;
    }

    if (pcmWorkletNode) {
        try {
            pcmWorkletNode.disconnect();
        } catch {}
        pcmWorkletNode = null;
    }

    if (micStream) {
        micStream.getTracks().forEach(t => t.stop());
        micStream = null;
    }

    clearAudioQueue();

    const overlay = document.getElementById('voicePanelOverlay');
    if (overlay) overlay.style.display = 'none';

    setVoiceStatus('Call ended', 'normal');
}

function switchToChatDrawer() {
    endVoiceCall();
    const drawer = document.getElementById('assistantDrawer');
    if (drawer) {
        drawer.style.display = 'flex';
        const input = document.getElementById('chatInput');
        if (input) input.focus();
    }
}

// ---------------------------------------------------------------------------
// Mid-Call Document Upload
// ---------------------------------------------------------------------------

async function handleMidCallUpload(e) {
    e.preventDefault();
    const docTypeSelect = document.getElementById('midCallDocType');
    const fileInput = document.getElementById('midCallFileInput');
    const statusMsg = document.getElementById('midCallStatusMsg');
    const uploadBtn = document.getElementById('midCallUploadBtn');

    if (!fileInput || !fileInput.files || fileInput.files.length === 0) {
        if (statusMsg) {
            statusMsg.textContent = 'Please select a file to upload.';
            statusMsg.style.display = 'block';
        }
        return;
    }

    const file = fileInput.files[0];
    const docType = docTypeSelect.value;
    const sessionId = currentVoiceSessionId || getOrCreateVoiceSessionId();

    uploadBtn.disabled = true;
    uploadBtn.textContent = 'Verifying...';
    if (statusMsg) {
        statusMsg.textContent = 'Uploading and verifying certificate...';
        statusMsg.style.display = 'block';
    }

    try {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('doc_type', docType);

        const res = await apiFetch(`/api/v1/voice/sessions/${sessionId}/documents`, {
            method: 'POST',
            formData: formData,
        });

        uploadBtn.disabled = false;
        uploadBtn.textContent = 'Upload & Verify';
        fileInput.value = '';

        if (statusMsg) {
            statusMsg.textContent = res.message || 'Document uploaded and verified successfully.';
            statusMsg.style.color = '#15803d';
        }
    } catch (err) {
        uploadBtn.disabled = false;
        uploadBtn.textContent = 'Upload & Verify';
        if (statusMsg) {
            statusMsg.textContent = err.message || 'Upload failed. Please check file format and size.';
            statusMsg.style.color = '#b91c1c';
        }
    }
}

// ---------------------------------------------------------------------------
// Persistent JanaSeva Voice Assistant (SpeechRecognition + MediaRecorder + TTS)
// ---------------------------------------------------------------------------

const VOICE_LANG_KEY = 'govai.voice_lang';
const VOICE_MUTED_KEY = 'govai.voice_muted';
const VOICE_HISTORY_KEY = 'govai.voice_history';
const VOICE_DRAWER_OPEN_KEY = 'govai.voice_drawer_open';
const VOICE_PENDING_ACTION_KEY = 'govai.voice_pending_action';

let activeVoiceLang = 'en-IN';
let isTtsMuted = false;
let speechRecognition = null;
let isListening = false;
let mediaRecorder = null;
let recordedChunks = [];
let fallbackStream = null;
let isRecordingFallback = false;

function mapPageLangToVoiceLang(pageLang) {
    if (pageLang === 'kn') return 'kn-IN';
    if (pageLang === 'hi') return 'hi-IN';
    return 'en-IN';
}

function getStoredVoiceLang() {
    try {
        if (typeof localStorage !== 'undefined') {
            const siteLang = localStorage.getItem('govai.lang');
            if (siteLang && ['en', 'hi', 'kn'].includes(siteLang)) {
                return mapPageLangToVoiceLang(siteLang);
            }
            const savedLocal = localStorage.getItem(VOICE_LANG_KEY);
            if (savedLocal && ['en-IN', 'kn-IN', 'hi-IN'].includes(savedLocal)) {
                return savedLocal;
            }
        }
        const saved = sessionStorage.getItem(VOICE_LANG_KEY);
        if (saved && ['en-IN', 'kn-IN', 'hi-IN'].includes(saved)) {
            return saved;
        }
    } catch {}
    return mapPageLangToVoiceLang(getLanguage());
}

function setActiveVoiceLang(lang, syncPage = false) {
    if (!['en-IN', 'kn-IN', 'hi-IN'].includes(lang)) return;
    activeVoiceLang = lang;
    try {
        if (typeof localStorage !== 'undefined') {
            localStorage.setItem(VOICE_LANG_KEY, lang);
        }
        sessionStorage.setItem(VOICE_LANG_KEY, lang);
    } catch {}
    document.querySelectorAll('[data-voice-lang]').forEach(btn => {
        if (btn.getAttribute('data-voice-lang') === lang) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });
    if (syncPage) {
        setLanguage(lang.split('-')[0]);
    }
    if (voiceSocket && voiceSocket.readyState === WebSocket.OPEN && isVoiceAuthenticated) {
        voiceSocket.send(JSON.stringify({ type: 'set_lang', lang: lang.split('-')[0] }));
    }
}

function setDrawerStatus(text, isListeningState = false) {
    const label = document.getElementById('drawerStatusLabel');
    const dot = document.getElementById('drawerStatusDot');
    if (label) label.textContent = text;
    if (dot) {
        dot.style.background = isListeningState ? '#f59e0b' : '#22c55e';
    }
}

function updateListeningBar(visible, title = 'Listening...', interim = '') {
    const bar = document.getElementById('voiceListeningBar');
    const titleEl = document.getElementById('listeningStatusTitle');
    const interimEl = document.getElementById('listeningInterimText');
    const micBtn = document.getElementById('chatLaunchVoiceBtn');
    if (bar) bar.style.display = visible ? 'flex' : 'none';
    if (titleEl) titleEl.textContent = title;
    if (interimEl) interimEl.textContent = interim || 'Speak naturally in your selected language';
    if (micBtn) {
        if (visible) micBtn.classList.add('recording');
        else micBtn.classList.remove('recording');
    }
}

function updateTtsButtonUI() {
    const btn = document.getElementById('ttsMuteToggleBtn');
    const icon = document.getElementById('ttsMuteIcon');
    if (btn) {
        if (isTtsMuted) btn.classList.add('muted');
        else btn.classList.remove('muted');
        btn.title = isTtsMuted ? 'Unmute Voice Output' : 'Mute / Stop Speaking';
    }
    if (icon) {
        icon.textContent = isTtsMuted ? '🔇' : '🔊';
    }
}

function stopSpeaking() {
    try {
        if (typeof window !== 'undefined' && window.speechSynthesis) {
            window.speechSynthesis.cancel();
        }
    } catch {}
}

function speakText(text, langCode) {
    if (isTtsMuted || !text) return;
    try {
        if (typeof window === 'undefined' || !window.speechSynthesis || typeof SpeechSynthesisUtterance === 'undefined') {
            return;
        }
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        const targetLang = langCode || activeVoiceLang || 'en-IN';
        utterance.lang = targetLang;
        utterance.rate = 1.0;

        const voices = window.speechSynthesis.getVoices ? window.speechSynthesis.getVoices() : [];
        if (Array.isArray(voices) && voices.length > 0) {
            const prefix = targetLang.split('-')[0].toLowerCase();
            const exact = voices.find(v => (v.lang || '').toLowerCase() === targetLang.toLowerCase());
            const partial = voices.find(v => (v.lang || '').toLowerCase().startsWith(prefix));
            if (exact || partial) {
                utterance.voice = exact || partial;
            }
        }
        window.speechSynthesis.speak(utterance);
    } catch {
        // Ignore TTS unsupported environments gracefully
    }
}

function saveMessageToHistory(role, text) {
    try {
        const raw = sessionStorage.getItem(VOICE_HISTORY_KEY);
        const list = raw ? JSON.parse(raw) : [];
        const next = Array.isArray(list) ? list.slice(-19) : [];
        next.push({ role, text });
        sessionStorage.setItem(VOICE_HISTORY_KEY, JSON.stringify(next));
    } catch {}
}

function restoreVoiceHistory() {
    try {
        const raw = sessionStorage.getItem(VOICE_HISTORY_KEY);
        if (!raw) return;
        const list = JSON.parse(raw);
        if (!Array.isArray(list) || list.length === 0) return;
        const feed = document.getElementById('chatMessages');
        if (!feed) return;
        list.forEach(item => {
            if (item && item.text) {
                appendChatMessage(item.role === 'user' ? 'user' : 'assistant', item.text, false);
            }
        });
    } catch {}
}

function normalizePathname(rawPath) {
    const clean = (rawPath || '/').split('?')[0].replace(/\/+$/, '') || '/';
    if (clean === '/shop-registration') return '/shop';
    if (clean === '/welfare-schemes') return '/schemes';
    return clean;
}

function waitForElement(selector, timeoutMs = 3000) {
    return new Promise((resolve) => {
        const existing = document.querySelector(selector);
        if (existing) {
            resolve(existing);
            return;
        }
        const started = Date.now();
        const timer = setInterval(() => {
            const el = document.querySelector(selector);
            if (el || (Date.now() - started) >= timeoutMs) {
                clearInterval(timer);
                resolve(el || null);
            }
        }, 100);
    });
}

function highlightVoiceField(el) {
    if (!el) return;
    el.classList.add('voice-field-highlight');
    setTimeout(() => {
        el.classList.remove('voice-field-highlight');
    }, 3500);
}

async function applyPageFormAction(action) {
    if (!action || typeof action !== 'object') return;
    const fields = action.fields && typeof action.fields === 'object' ? action.fields : {};
    const currentPath = normalizePathname(window.location.pathname);
    const targetRoute = normalizePathname(action.route || currentPath);

    if (targetRoute === '/shop' && currentPath === '/shop') {
        await waitForElement('#shopSchemesList .shop-scheme-card');
        if (fields.scheme_code) {
            const radio = document.getElementById(`scheme_${fields.scheme_code}`);
            if (radio) {
                const card = radio.closest('.shop-scheme-card') || radio;
                card.click();
                highlightVoiceField(card);
            }
        }
        await waitForElement('#dynamicFormFieldsContainer input');

        if (fields.shop_name) {
            const nameInput = document.getElementById('input_shop_name');
            if (nameInput) {
                nameInput.value = String(fields.shop_name);
                nameInput.dispatchEvent(new Event('input', { bubbles: true }));
                highlightVoiceField(nameInput);
            }
        }
        if (fields.employee_count !== undefined && fields.employee_count !== null) {
            const empInput = document.getElementById('input_employee_count');
            if (empInput) {
                empInput.value = String(fields.employee_count);
                empInput.dispatchEvent(new Event('input', { bubbles: true }));
                highlightVoiceField(empInput);
            }
        }
        if (typeof fields.commercial_zone === 'boolean') {
            const zoneCheck = document.getElementById('input_commercial_zone');
            if (zoneCheck) {
                zoneCheck.checked = fields.commercial_zone;
                zoneCheck.dispatchEvent(new Event('change', { bubbles: true }));
                highlightVoiceField(zoneCheck.closest('.form-check') || zoneCheck);
            }
        }

        const inputsSection = document.getElementById('shopInputsSection');
        if (inputsSection && Object.keys(fields).length > 0) {
            inputsSection.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }

        if (action.type === 'check_eligibility') {
            const checkBtn = document.getElementById('checkShopEligibilityBtn');
            if (checkBtn) checkBtn.click();
        }
        return;
    }

    if (targetRoute === '/schemes' && currentPath === '/schemes') {
        await waitForElement('#domainTabs');
        if (fields.domain) {
            const tab = document.querySelector(`#domainTabs .cat-pill[data-domain="${fields.domain}"]`);
            if (tab) {
                tab.click();
                highlightVoiceField(tab);
            }
        }
        if (fields.search) {
            const searchInput = document.getElementById('schemeSearchInput');
            if (searchInput) {
                searchInput.value = String(fields.search);
                searchInput.dispatchEvent(new Event('input', { bubbles: true }));
                highlightVoiceField(searchInput);
            }
        }
        return;
    }

    if (targetRoute === '/healthcare' && currentPath === '/healthcare') {
        await waitForElement('#facilitySearchForm');
        if (fields.specialty) {
            const specSelect = document.getElementById('specialtySelect');
            if (specSelect) {
                specSelect.value = String(fields.specialty);
                specSelect.dispatchEvent(new Event('change', { bubbles: true }));
                highlightVoiceField(specSelect);
            }
        }
        if (fields.pincode) {
            const pinInput = document.getElementById('pincodeInput');
            if (pinInput) {
                pinInput.value = String(fields.pincode);
                pinInput.dispatchEvent(new Event('input', { bubbles: true }));
                highlightVoiceField(pinInput);
            }
        }
        const searchBtn = document.getElementById('searchFacilitiesBtn');
        if (searchBtn && (action.type === 'check_eligibility' || Object.keys(fields).length > 0)) {
            searchBtn.click();
        }
    }
}

async function handleVoiceBrainAction(action) {
    if (!action || !action.type || action.type === 'none') return;
    const currentPath = normalizePathname(window.location.pathname);
    const targetRoute = normalizePathname(action.route || currentPath);
    const hasFields = action.fields && Object.keys(action.fields).length > 0;

    if (action.type === 'navigate' && targetRoute && targetRoute !== currentPath) {
        try {
            sessionStorage.setItem(VOICE_DRAWER_OPEN_KEY, '1');
            if (hasFields) {
                sessionStorage.setItem(
                    VOICE_PENDING_ACTION_KEY,
                    JSON.stringify({ type: 'fill_form', route: targetRoute, fields: action.fields })
                );
            }
        } catch {}
        window.location.href = targetRoute;
        return;
    }

    await applyPageFormAction(action);
}

function renderVoiceSuggestions(prompts) {
    const suggestionsBar = document.getElementById('chatSuggestions');
    if (!suggestionsBar) return;
    if (!Array.isArray(prompts) || prompts.length === 0) return;

    suggestionsBar.innerHTML = '';
    prompts.slice(0, 3).forEach(promptText => {
        const pill = document.createElement('button');
        pill.type = 'button';
        pill.className = 'suggestion-pill voice-demo-chip';
        pill.textContent = promptText;
        pill.addEventListener('click', () => {
            sendChatMessage(promptText);
        });
        suggestionsBar.appendChild(pill);
    });
    suggestionsBar.style.display = 'flex';
}

function applyVoiceConverseResponse(res) {
    if (res.session_id) {
        assistSessionId = res.session_id;
        try {
            sessionStorage.setItem(ASSIST_SESSION_KEY, res.session_id);
        } catch {}
    }

    const replyText = res.reply_text || '';
    appendChatMessage('assistant', replyText);

    if (Array.isArray(res.suggested_prompts) && res.suggested_prompts.length > 0) {
        renderVoiceSuggestions(res.suggested_prompts);
    }

    const spoken = res.spoken_text || replyText;
    if (spoken) {
        speakText(spoken, res.language || activeVoiceLang);
    }

    if (res.action) {
        handleVoiceBrainAction(res.action);
    }
}

async function sendChatMessage(messageText, retryContainer = null) {
    if (!messageText || !messageText.trim()) return;
    const text = messageText.trim();

    const messagesFeed = document.getElementById('chatMessages');
    const typingIndicator = document.getElementById('chatTypingIndicator');
    const confirmationBar = document.getElementById('chatConfirmationBar');
    const input = document.getElementById('chatInput');

    if (confirmationBar) confirmationBar.style.display = 'none';

    if (!retryContainer) {
        appendChatMessage('user', text);
        if (input) input.value = '';
    } else {
        retryContainer.remove();
    }

    if (typingIndicator) typingIndicator.style.display = 'flex';
    if (messagesFeed) messagesFeed.scrollTop = messagesFeed.scrollHeight;

    assistSessionId = getOrCreateAssistSessionId();
    const currentPage = normalizePathname(window.location.pathname);

    try {
        const res = await apiFetch('/api/v1/voice/converse', {
            method: 'POST',
            body: {
                transcript: text,
                language: activeVoiceLang,
                current_page: currentPage,
                session_id: assistSessionId,
            },
        });

        if (typingIndicator) typingIndicator.style.display = 'none';
        applyVoiceConverseResponse(res);
    } catch (err) {
        if (typingIndicator) typingIndicator.style.display = 'none';
        renderChatRetryBox(text, err);
    }
}

async function uploadRecordedAudioBlob(blob, mimeType) {
    const typingIndicator = document.getElementById('chatTypingIndicator');
    if (typingIndicator) typingIndicator.style.display = 'flex';
    setDrawerStatus('Processing audio...');

    assistSessionId = getOrCreateAssistSessionId();
    const currentPage = normalizePathname(window.location.pathname);
    const ext = (mimeType || '').includes('wav') ? 'wav' : 'webm';

    try {
        const formData = new FormData();
        formData.append('file', blob, `voice_query.${ext}`);
        formData.append('language', activeVoiceLang);
        formData.append('current_page', currentPage);
        formData.append('session_id', assistSessionId);

        const res = await apiFetch('/api/v1/voice/audio', {
            method: 'POST',
            formData: formData,
        });

        if (typingIndicator) typingIndicator.style.display = 'none';
        setDrawerStatus('Voice & Text Ready');

        if (res.transcript) {
            appendChatMessage('user', res.transcript);
        }
        applyVoiceConverseResponse(res);
    } catch (err) {
        if (typingIndicator) typingIndicator.style.display = 'none';
        setDrawerStatus('Voice & Text Ready');
        appendChatMessage('assistant', err.message || 'Unable to process audio clip. Please type your request below.');
    }
}

function stopFallbackRecorder() {
    isRecordingFallback = false;
    updateListeningBar(false);
    setDrawerStatus('Voice & Text Ready');
    if (mediaRecorder && mediaRecorder.state !== 'inactive') {
        try {
            mediaRecorder.stop();
        } catch {}
    }
    if (fallbackStream) {
        fallbackStream.getTracks().forEach(t => t.stop());
        fallbackStream = null;
    }
}

async function startFallbackMediaRecorder() {
    if (isRecordingFallback) {
        stopFallbackRecorder();
        return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === 'undefined') {
        appendChatMessage('assistant', 'Microphone recording is not supported in this browser. Please type your question or tap a quick command chip.');
        return;
    }
    try {
        fallbackStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const mimeType = MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported('audio/webm')
            ? 'audio/webm'
            : '';
        recordedChunks = [];
        mediaRecorder = mimeType ? new MediaRecorder(fallbackStream, { mimeType }) : new MediaRecorder(fallbackStream);

        mediaRecorder.ondataavailable = (ev) => {
            if (ev.data && ev.data.size > 0) recordedChunks.push(ev.data);
        };
        mediaRecorder.onstop = async () => {
            const actualMime = mediaRecorder?.mimeType || 'audio/webm';
            const blob = new Blob(recordedChunks, { type: actualMime });
            if (fallbackStream) {
                fallbackStream.getTracks().forEach(t => t.stop());
                fallbackStream = null;
            }
            if (blob.size > 0) {
                await uploadRecordedAudioBlob(blob, actualMime);
            }
        };

        isRecordingFallback = true;
        setDrawerStatus('Recording Audio...', true);
        updateListeningBar(true, 'Recording voice clip...', 'Tap Stop when finished speaking');
        mediaRecorder.start();
    } catch {
        isRecordingFallback = false;
        updateListeningBar(false);
        appendChatMessage('assistant', 'Microphone permission denied or unavailable. You can type your request or tap a quick command chip.');
    }
}

function stopSpeechRecognition() {
    isListening = false;
    updateListeningBar(false);
    setDrawerStatus('Voice & Text Ready');
    if (speechRecognition) {
        try {
            speechRecognition.stop();
        } catch {}
        speechRecognition = null;
    }
}

function toggleVoiceInput() {
    stopSpeaking();

    if (isListening) {
        stopSpeechRecognition();
        return;
    }
    if (isRecordingFallback) {
        stopFallbackRecorder();
        return;
    }

    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
        startFallbackMediaRecorder();
        return;
    }

    try {
        const rec = new SpeechRec();
        speechRecognition = rec;
        rec.lang = activeVoiceLang;
        rec.interimResults = true;
        rec.maxAlternatives = 1;
        rec.continuous = false;

        let finalTranscript = '';

        rec.onstart = () => {
            isListening = true;
            setDrawerStatus('Listening...', true);
            updateListeningBar(true, `Listening (${activeVoiceLang})...`, 'Speak naturally...');
        };

        rec.onresult = (event) => {
            let interim = '';
            for (let i = event.resultIndex; i < event.results.length; i++) {
                const text = event.results[i][0]?.transcript || '';
                if (event.results[i].isFinal) {
                    finalTranscript += text + ' ';
                } else {
                    interim += text;
                }
            }
            updateListeningBar(true, `Listening (${activeVoiceLang})...`, (finalTranscript + interim).trim());
        };

        rec.onerror = (event) => {
            const errCode = event?.error || '';
            isListening = false;
            speechRecognition = null;
            updateListeningBar(false);
            setDrawerStatus('Voice & Text Ready');

            if (errCode === 'not-allowed') {
                appendChatMessage('assistant', 'Microphone access was denied. Please allow mic access or type your message.');
            } else if (errCode !== 'aborted' && errCode !== 'no-speech') {
                // Automatic fallback to MediaRecorder -> /api/v1/voice/audio
                startFallbackMediaRecorder();
            }
        };

        rec.onend = () => {
            const captured = finalTranscript.trim();
            isListening = false;
            speechRecognition = null;
            updateListeningBar(false);
            setDrawerStatus('Voice & Text Ready');
            if (captured) {
                sendChatMessage(captured);
            }
        };

        rec.start();
    } catch {
        isListening = false;
        speechRecognition = null;
        startFallbackMediaRecorder();
    }
}

function appendChatMessage(role, text, persist = true) {
    const feed = document.getElementById('chatMessages');
    if (!feed) return;

    const msgDiv = document.createElement('div');
    msgDiv.className = `message ${role === 'user' ? 'user-msg' : 'assistant-msg'}`;

    const bubble = document.createElement('div');
    bubble.className = 'message-bubble';
    const p = document.createElement('p');
    p.textContent = text;
    p.style.margin = '0';
    bubble.appendChild(p);
    msgDiv.appendChild(bubble);

    feed.appendChild(msgDiv);
    feed.scrollTop = feed.scrollHeight;

    if (persist) {
        saveMessageToHistory(role, text);
    }
}

function appendApplicationCard(refNo) {
    const feed = document.getElementById('chatMessages');
    if (!feed) return;

    const cardDiv = document.createElement('div');
    cardDiv.className = 'chat-card';

    const title = document.createElement('span');
    title.className = 'chat-card-title';
    title.textContent = 'Application Generated';

    const p = document.createElement('p');
    p.style.margin = '0 0 0.5rem 0';
    p.textContent = `Ref: ${refNo}`;

    const link = document.createElement('a');
    link.href = `/applications/${encodeURIComponent(refNo)}`;
    link.className = 'btn btn-primary btn-sm';
    link.textContent = 'View Application Details';

    cardDiv.appendChild(title);
    cardDiv.appendChild(p);
    cardDiv.appendChild(link);

    feed.appendChild(cardDiv);
    feed.scrollTop = feed.scrollHeight;
}

function renderChatRetryBox(originalMessage, err) {
    const feed = document.getElementById('chatMessages');
    if (!feed) return;

    const retryBox = document.createElement('div');
    retryBox.className = 'message assistant-msg';

    const bubble = document.createElement('div');
    bubble.className = 'message-bubble';
    bubble.style.borderLeft = '3px solid #ef4444';

    const p = document.createElement('p');
    p.style.margin = '0 0 0.5rem 0';
    p.style.color = '#991b1b';
    p.textContent = err.status === 429
        ? 'Rate limit reached. Please wait a moment before sending again.'
        : 'Service temporarily unavailable. Please retry.';

    const retryBtn = document.createElement('button');
    retryBtn.type = 'button';
    retryBtn.className = 'btn btn-outline btn-sm';
    retryBtn.textContent = 'Retry';
    retryBtn.addEventListener('click', () => {
        sendChatMessage(originalMessage, retryBox);
    });

    bubble.appendChild(p);
    bubble.appendChild(retryBtn);
    retryBox.appendChild(bubble);

    feed.appendChild(retryBox);
    feed.scrollTop = feed.scrollHeight;
}

// ---------------------------------------------------------------------------
// Language Switch Listener
// ---------------------------------------------------------------------------

function setupLanguageSynchronization() {
    window.addEventListener('languagechange', (e) => {
        const nextLang = e?.detail?.lang || getLanguage();
        setActiveVoiceLang(mapPageLangToVoiceLang(nextLang), false);
    });

    document.querySelectorAll('[data-voice-lang]').forEach(btn => {
        btn.addEventListener('click', () => {
            const vLang = btn.getAttribute('data-voice-lang');
            if (vLang) {
                setActiveVoiceLang(vLang, true);
            }
        });
    });
}

// ---------------------------------------------------------------------------
// Initialization
// ---------------------------------------------------------------------------

document.addEventListener('DOMContentLoaded', async () => {
    const session = getSession();
    const isCitizen = Boolean(session && session.role === 'citizen');
    const launcher = document.getElementById('assistantLauncher');
    const drawer = document.getElementById('assistantDrawer');

    // Always display the JanaSeva Voice Assistant dock across all citizen portal pages
    if (launcher) {
        launcher.style.display = 'block';
    }

    // Restore voice language & TTS mute preference
    activeVoiceLang = getStoredVoiceLang();
    setActiveVoiceLang(activeVoiceLang);

    try {
        isTtsMuted = sessionStorage.getItem(VOICE_MUTED_KEY) === '1';
    } catch {}
    updateTtsButtonUI();

    restoreVoiceHistory();

    // Show drawer if it remained open across a voice-triggered navigation
    try {
        if (sessionStorage.getItem(VOICE_DRAWER_OPEN_KEY) === '1' && drawer) {
            drawer.style.display = 'flex';
        }
    } catch {}

    // Launcher click -> toggle drawer
    const launcherBtn = document.getElementById('assistantLauncherBtn');
    if (launcherBtn && drawer) {
        launcherBtn.addEventListener('click', () => {
            const isHidden = drawer.style.display === 'none' || !drawer.style.display;
            drawer.style.display = isHidden ? 'flex' : 'none';
            try {
                sessionStorage.setItem(VOICE_DRAWER_OPEN_KEY, isHidden ? '1' : '0');
            } catch {}
            if (isHidden) {
                const input = document.getElementById('chatInput');
                if (input) input.focus();
            }
        });
    }

    // Drawer close button
    const closeBtn = document.getElementById('drawerCloseBtn');
    if (closeBtn && drawer) {
        closeBtn.addEventListener('click', () => {
            drawer.style.display = 'none';
            stopSpeaking();
            if (isListening) stopSpeechRecognition();
            if (isRecordingFallback) stopFallbackRecorder();
            try {
                sessionStorage.setItem(VOICE_DRAWER_OPEN_KEY, '0');
            } catch {}
        });
    }

    // TTS Mute / Stop Speaking toggle
    const ttsMuteToggleBtn = document.getElementById('ttsMuteToggleBtn');
    if (ttsMuteToggleBtn) {
        ttsMuteToggleBtn.addEventListener('click', () => {
            isTtsMuted = !isTtsMuted;
            if (isTtsMuted) stopSpeaking();
            try {
                sessionStorage.setItem(VOICE_MUTED_KEY, isTtsMuted ? '1' : '0');
            } catch {}
            updateTtsButtonUI();
        });
    }

    // Primary Microphone button in drawer footer (SpeechRecognition -> MediaRecorder fallback)
    const launchVoiceIconBtn = document.getElementById('chatLaunchVoiceBtn');
    if (launchVoiceIconBtn) {
        launchVoiceIconBtn.addEventListener('click', toggleVoiceInput);
    }

    const stopListeningBtn = document.getElementById('stopListeningBtn');
    if (stopListeningBtn) {
        stopListeningBtn.addEventListener('click', () => {
            if (isListening) stopSpeechRecognition();
            if (isRecordingFallback) stopFallbackRecorder();
        });
    }

    // Demo quick voice chips
    document.querySelectorAll('.voice-demo-chip[data-demo-prompt]').forEach(chip => {
        chip.addEventListener('click', () => {
            const promptText = chip.getAttribute('data-demo-prompt');
            if (promptText) sendChatMessage(promptText);
        });
    });

    // Live WebSocket Voice Call modal (available when signed in as citizen)
    const switchToVoiceBtn = document.getElementById('drawerSwitchToVoiceBtn');
    if (switchToVoiceBtn) {
        switchToVoiceBtn.style.display = isCitizen ? 'inline-flex' : 'none';
        switchToVoiceBtn.addEventListener('click', startVoiceCall);
    }

    // Chat form submission
    const chatForm = document.getElementById('chatForm');
    const chatInput = document.getElementById('chatInput');
    if (chatForm && chatInput) {
        chatForm.addEventListener('submit', (e) => {
            e.preventDefault();
            sendChatMessage(chatInput.value);
        });
    }

    // Legacy / Authenticated WebSocket Voice Modal Controls
    const voiceCloseBtn = document.getElementById('voiceCloseBtn');
    if (voiceCloseBtn) {
        voiceCloseBtn.addEventListener('click', endVoiceCall);
    }

    const voiceEndCallBtn = document.getElementById('voiceEndCallBtn');
    if (voiceEndCallBtn) {
        voiceEndCallBtn.addEventListener('click', endVoiceCall);
    }

    const typeInsteadBtn = document.getElementById('voiceTypeInsteadBtn');
    if (typeInsteadBtn) {
        typeInsteadBtn.addEventListener('click', switchToChatDrawer);
    }

    const muteToggleBtn = document.getElementById('voiceMuteToggleBtn');
    const muteText = document.getElementById('voiceMuteText');
    const micCircle = document.getElementById('voiceMicCircle');
    if (muteToggleBtn) {
        muteToggleBtn.addEventListener('click', () => {
            isMicMuted = !isMicMuted;
            if (muteText) muteText.textContent = isMicMuted ? 'Unmute' : 'Mute';
            if (micCircle) {
                if (isMicMuted) micCircle.classList.add('muted');
                else micCircle.classList.remove('muted');
            }
            if (isMicMuted) {
                setVoiceStatus('Microphone muted', 'normal');
            } else {
                setVoiceStatus('Listening...', 'active');
            }
        });
    }

    const midCallForm = document.getElementById('voiceMidCallForm');
    if (midCallForm) {
        midCallForm.addEventListener('submit', handleMidCallUpload);
    }

    setupLanguageSynchronization();

    // Execute any pending cross-page form-fill action queued by voice navigation
    try {
        const pendingRaw = sessionStorage.getItem(VOICE_PENDING_ACTION_KEY);
        if (pendingRaw) {
            sessionStorage.removeItem(VOICE_PENDING_ACTION_KEY);
            const pendingAction = JSON.parse(pendingRaw);
            await applyPageFormAction(pendingAction);
        }
    } catch {}
});
