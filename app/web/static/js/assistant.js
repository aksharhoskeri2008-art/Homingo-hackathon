// JANASEVA AI - Citizen AI Assistant & Real-Time Voice WebSocket Client
import { apiFetch, getSession, idempotencyKey } from './api.js';
import { getLanguage } from './i18n.js';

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
// Chat Drawer Operations (POST /api/v1/assist)
// ---------------------------------------------------------------------------

async function sendChatMessage(messageText, retryContainer = null) {
    if (!messageText || !messageText.trim()) return;
    const text = messageText.trim();

    const session = getSession();
    if (!session || session.role !== 'citizen') {
        window.location.href = '/login';
        return;
    }

    const messagesFeed = document.getElementById('chatMessages');
    const typingIndicator = document.getElementById('chatTypingIndicator');
    const confirmationBar = document.getElementById('chatConfirmationBar');
    const suggestionsBar = document.getElementById('chatSuggestions');
    const input = document.getElementById('chatInput');

    if (confirmationBar) confirmationBar.style.display = 'none';
    if (suggestionsBar) suggestionsBar.style.display = 'none';

    // If this is not a retry of a previous failed message, append user message
    if (!retryContainer) {
        appendChatMessage('user', text);
        if (input) input.value = '';
    } else {
        retryContainer.remove();
    }

    if (typingIndicator) typingIndicator.style.display = 'flex';
    if (messagesFeed) messagesFeed.scrollTop = messagesFeed.scrollHeight;

    assistSessionId = getOrCreateAssistSessionId();
    const lang = getLanguage();

    try {
        const res = await apiFetch('/api/v1/assist', {
            method: 'POST',
            body: {
                citizen_id: session.citizen_id,
                message: text,
                lang: lang,
                session_id: assistSessionId,
            },
        });

        if (typingIndicator) typingIndicator.style.display = 'none';

        if (res.session_id) {
            assistSessionId = res.session_id;
            try {
                sessionStorage.setItem(ASSIST_SESSION_KEY, res.session_id);
            } catch {}
        }

        // Render assistant response
        appendChatMessage('assistant', res.reply || '');

        // Render application card if application_ref returned
        if (res.application_ref) {
            appendApplicationCard(res.application_ref);
        }

        // Handle Suggested Actions & Yes/No Confirmation buttons
        handleAssistantSuggestions(res.reply, res.suggested_actions, lang);
    } catch (err) {
        if (typingIndicator) typingIndicator.style.display = 'none';
        renderChatRetryBox(text, err);
    }
}

function appendChatMessage(role, text) {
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

function handleAssistantSuggestions(replyText, suggestedActions, lang) {
    const confirmationBar = document.getElementById('chatConfirmationBar');
    const confirmPrompt = document.getElementById('chatConfirmationPrompt');
    const confirmYesBtn = document.getElementById('chatConfirmYesBtn');
    const confirmNoBtn = document.getElementById('chatConfirmNoBtn');
    const suggestionsBar = document.getElementById('chatSuggestions');

    const langConfig = YES_NO_MAP[lang] || YES_NO_MAP.en;

    // Check if the reply is a confirmation question
    const isQuestion = replyText && (replyText.includes('?') || replyText.includes('ಸಲ್ಲಿಸಬೇಕೇ') || replyText.includes('स्वीकृत करें'));

    if (isQuestion && confirmationBar && confirmYesBtn && confirmNoBtn) {
        confirmYesBtn.textContent = langConfig.yesLabel;
        confirmNoBtn.textContent = langConfig.noLabel;
        if (confirmPrompt) confirmPrompt.textContent = 'Please confirm:';

        // Clear existing listeners by replacing clone
        const newYes = confirmYesBtn.cloneNode(true);
        const newNo = confirmNoBtn.cloneNode(true);
        confirmYesBtn.parentNode.replaceChild(newYes, confirmYesBtn);
        confirmNoBtn.parentNode.replaceChild(newNo, confirmNoBtn);

        newYes.addEventListener('click', () => {
            confirmationBar.style.display = 'none';
            sendChatMessage(langConfig.yes);
        });

        newNo.addEventListener('click', () => {
            confirmationBar.style.display = 'none';
            sendChatMessage(langConfig.no);
        });

        confirmationBar.style.display = 'flex';
    }

    // Render non-confirmation suggested action pills
    if (Array.isArray(suggestedActions) && suggestedActions.length > 0 && suggestionsBar) {
        suggestionsBar.innerHTML = '';
        suggestedActions.forEach(action => {
            const pill = document.createElement('button');
            pill.type = 'button';
            pill.className = 'suggestion-pill';
            pill.textContent = action;
            pill.addEventListener('click', () => {
                suggestionsBar.style.display = 'none';
                sendChatMessage(action);
            });
            suggestionsBar.appendChild(pill);
        });
        suggestionsBar.style.display = 'flex';
    }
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
    document.querySelectorAll('[data-lang-btn]').forEach(btn => {
        btn.addEventListener('click', () => {
            const lang = btn.getAttribute('data-lang-btn');
            if (lang) {
                // If live voice WebSocket is active, notify the server dynamically
                if (voiceSocket && voiceSocket.readyState === WebSocket.OPEN && isVoiceAuthenticated) {
                    voiceSocket.send(JSON.stringify({ type: 'set_lang', lang: lang }));
                }
            }
        });
    });
}

// ---------------------------------------------------------------------------
// Initialization
// ---------------------------------------------------------------------------

document.addEventListener('DOMContentLoaded', () => {
    const session = getSession();
    const isCitizen = session && session.role === 'citizen';
    const launcher = document.getElementById('assistantLauncher');
    const drawer = document.getElementById('assistantDrawer');

    // Only display launcher for authenticated citizens
    if (launcher) {
        if (isCitizen) {
            launcher.style.display = 'block';
        } else {
            launcher.style.display = 'none';
        }
    }

    if (!isCitizen) return;

    // Launcher click -> toggle drawer
    const launcherBtn = document.getElementById('assistantLauncherBtn');
    if (launcherBtn && drawer) {
        launcherBtn.addEventListener('click', () => {
            if (drawer.style.display === 'none' || !drawer.style.display) {
                drawer.style.display = 'flex';
                const input = document.getElementById('chatInput');
                if (input) input.focus();
            } else {
                drawer.style.display = 'none';
            }
        });
    }

    // Drawer close button
    const closeBtn = document.getElementById('drawerCloseBtn');
    if (closeBtn && drawer) {
        closeBtn.addEventListener('click', () => {
            drawer.style.display = 'none';
        });
    }

    // Switch to voice from chat drawer
    const switchToVoiceBtn = document.getElementById('drawerSwitchToVoiceBtn');
    if (switchToVoiceBtn) {
        switchToVoiceBtn.addEventListener('click', startVoiceCall);
    }

    const launchVoiceIconBtn = document.getElementById('chatLaunchVoiceBtn');
    if (launchVoiceIconBtn) {
        launchVoiceIconBtn.addEventListener('click', startVoiceCall);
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

    // Voice Modal Controls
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

    // Mute / Unmute Mic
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

    // Mid-Call Document Upload
    const midCallForm = document.getElementById('voiceMidCallForm');
    if (midCallForm) {
        midCallForm.addEventListener('submit', handleMidCallUpload);
    }

    // Multilingual synchronization
    setupLanguageSynchronization();
});
