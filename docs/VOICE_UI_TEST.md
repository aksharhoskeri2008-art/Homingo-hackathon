# JANASEVA AI - Citizen Voice Screen & Assistant UI Verification Manual

This document provides a comprehensive test checklist and operational guide for the Citizen Chat Drawer and Real-Time Voice WebSocket Panel in JANASEVA AI.

---

## 1. Architecture Overview

### 1.1 Assistant Chat Drawer
- **Endpoint**: `POST /api/v1/assist`
- **Scope**: Authenticated citizens only (`sessionStorage.getItem("govai.session")`).
- **Visibility**: Excluded on `/login`, `/register`, and all officer portals (`/officer/*`).
- **State**: Maintains persistent `session_id` in `sessionStorage` (`govai.assist_session_id`).
- **Interactions**:
  - Multilingual chat support (EN, HI, KN).
  - Quick Yes/No confirmation buttons for scheme inquiries.
  - Suggested action pills.
  - Application cards linking to `/applications/{ref_no}`.
  - Typing indicator during in-flight requests.
  - Rate limit (`429`) and `5xx` error retry controls.

### 1.2 Real-Time Voice Screen
- **Endpoint**: `ws://<host>:<port>/api/v1/voice/ws` (or `wss://`)
- **Protocol**: Raw 16 kHz 16-bit mono Little-Endian PCM audio frames (20 ms / 640 bytes).
- **Client Audio Worklet**: [pcm-worklet.js](file:///d:/UVCE/Hackathon/Homingo%20hackathon/app/web/static/js/pcm-worklet.js) loaded via `AudioContext.audioWorklet.addModule('/assets/js/pcm-worklet.js')`.
- **Security**: Token is passed **only** inside the first JSON `auth` message over the socket; tokens are strictly forbidden in URL query parameters.

---

## 2. Event-by-Event Verification Checklist

| Protocol Event / Code | Expected UI Behavior | Verification Step |
|---|---|---|
| **Handshake / `auth`** | Client opens WebSocket and sends `{"type": "auth", "token": "...", "lang": "...", "session_id": "..."}`. No tokens in URL. | Open Network tab -> WS -> verify first frame is JSON text auth frame. |
| **`ready`** | Server acknowledges auth with session details; status badge turns green ("Connected & Listening"), mic visualizer becomes ready. | Verify header dot turns green and "Connected & Listening" is displayed. |
| **`vad_speech_start`** | Energy VAD detects citizen speech; visualizer rings pulsate with concentric expanding waves (`.listening` class). | Speak into microphone; verify visualizer rings expand and pulse. |
| **`vad_speech_end`** | Trailing silence detected; visualizer rings stop pulsing, label displays "Processing your speech...". | Pause speech; verify visualizer stops pulsing and shows processing. |
| **`transcript`** | Final STT transcript is delivered; rendered under "You:" in the live transcript box with `textContent`. | Verify spoken utterance appears accurately in blue transcript entry. |
| **`assistant_text`** | Streaming response sentences delivered sequentially; rendered under "Assistant:" in green transcript entry. | Verify assistant response streams sentence-by-sentence. |
| **`audio_chunk`** | Base64 WAV chunks decoded via `AudioContext.decodeAudioData` and queued; played sequentially without gaps or overlaps. | Listen to synthesized voice output; verify clean playback. |
| **`interrupted`** | Citizen speaks while assistant is talking (barge-in); active audio playback stops immediately and playback queue is flushed. | Speak while assistant is talking; verify speech cuts off instantly. |
| **`application_submitted`** | Citizen confirms benefit filing; green application card is rendered with reference number and link to `/applications/{ref_no}`. | Confirm scheme application in voice; verify application card appears with track link. |
| **`document_verified`** | Document uploaded mid-call is verified; status banner (`VERIFIED` or `NEEDS_REVIEW`) appears in transcript feed. | Upload document mid-call; verify notification badge and spoken response. |
| **`turn_complete`** | Turn completed; status transitions back to "Ready" and mic awaits next citizen utterance. | Verify status transitions to "Ready" at the end of the response. |

---

## 3. Error Handling & Close Code Verification

| Scenario / Code | Expected UI Response | Verification Action |
|---|---|---|
| **`AUTH_FAILED`** | Red alert banner: *"Authentication failed. Please sign in again."* | Simulate invalid token in auth payload. |
| **`STT_FAILED`** | Red alert banner: *"Could not understand audio clearly. Please try speaking again."* | Send empty/corrupt audio frames. |
| **`SUPERSEDED` / `4409`** | Red alert banner: *"Voice session was opened in another browser tab or device."* Call terminated cleanly. | Open second browser tab with the same citizen session. |
| **`RATE_LIMIT_EXCEEDED`** | Red alert banner: *"Rate limit reached. Please wait a moment before speaking again."* | Trigger rapid voice turns exceeding 20/min. |
| **`4401` Unauthorized** | Red alert banner: *"Authentication expired. Please log in again to continue."* | Revoke citizen token or wait for expiration. |
| **Unexpected Disconnect** | Auto-reconnection attempted **once** using the exact same `session_id` after a 1-second pause. | Temporarily drop network or force server socket reset. |
| **Microphone Denied** | Yellow banner: *"Microphone access was denied or is unavailable. Please check permissions or use 'Type instead'."* | Block microphone in browser permissions prompt. |
| **Headphones Hint** | Top banner displays: *"Recommendation: Use headphones to avoid audio feedback."* | Present by default in voice modal. |
| **"Type instead"** | Clicking *"Type Instead"* ends voice call and opens the text chat drawer with focused input. | Click "Type Instead" button in voice modal. |

---

## 4. Mid-Call Document Upload Verification

1. Start an active voice session (`🎙️ Voice Call`).
2. Navigate to the **Mid-Call Document Upload** section in the voice modal.
3. Select document type (e.g., `Income Certificate`).
4. Choose a file (`.png`, `.jpg`, `.pdf` < 5MB).
5. Click **Upload & Verify**:
   - Sends `POST /api/v1/voice/sessions/{session_id}/documents` with multipart `FormData`.
   - While on call: the server pushes `document_verified` event + streaming spoken voice audio over the active WebSocket.
   - If socket is disconnected: UI displays HTTP response text in the status label.

---

## 5. Multilingual Synchronization Checklist

1. Click language button (`EN`, `ಕನ್ನಡ`, `हिन्दी`) in the top announcement bar:
   - UI strings update dynamically via `applyTranslations()`.
   - Chat assistant reflects selected language for Yes/No quick replies:
     - English: `Yes` / `No`
     - Kannada: `ಹೌದು` / `ಇಲ್ಲ`
     - Hindi: `हाँ` / `नहीं`
   - If a voice WebSocket connection is active, client automatically sends:
     ```json
     {"type": "set_lang", "lang": "kn"}
     ```
   - Subsequent assistant spoken responses switch to the newly selected language.
