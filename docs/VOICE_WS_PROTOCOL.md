# Real-Time Voice WebSocket Protocol Specification

## Overview

The GovAI Real-Time Voice WebSocket endpoint (`/api/v1/voice/ws`) facilitates low-latency, bidirectional, streaming voice conversations with citizens. It integrates real-time Voice Activity Detection (VAD), streaming Speech-to-Text (STT), deterministic/LLM assist orchestration, incremental sentence-level Text-to-Speech (TTS), and barge-in interruption.

### Session ID & Call Lifecycle
The `session_id` provided during client authentication (or auto-assigned as a UUID) serves as the persistent conversation and call session identifier across GovAI services. It correlates:
- Live WebSocket turns and PII-masked audit logs (`CallSession` & `CallTurn`)
- Mid-call document uploads (`POST /api/v1/voice/sessions/{session_id}/documents`)
- Spoken voice push notifications on document verification
- Post-call automated summary generation and optional HMAC-SHA256 signed webhook delivery.

---

## Connection & Handshake

### Endpoint
`ws://<host>:<port>/api/v1/voice/ws` (or `wss://`)

### Security Rules
- **Origin Validation (Non-Demo Mode)**: When `DEMO_MODE=false`, connections must originate from either:
  1. A same-origin client (where `Origin` netloc matches the request `Host` header, e.g. the same-origin Web UI on port 8000), or
  2. An origin explicitly listed in `WS_ALLOWED_ORIGINS`.
  Any foreign or unauthorized origin is immediately rejected and closed with code `4403` before handshake acceptance or authentication.
- **No Query Tokens**: Tokens passed in the URL or query string (e.g. `?token=...`) are strictly prohibited and immediately rejected with closure code `4401`.
- **First-Message Authentication**: The first message sent by the client must be a JSON text frame containing the citizen token.
- **Auth Timeout**: Authentication must complete within **5 seconds** of connection establishment. If no valid auth message is received within 5 seconds, the server closes the connection with code `4408`.
- **Single Active Connection**: Only one active WebSocket connection is permitted per citizen. A new incoming connection will supersede the older connection by sending `{"type": "error", "code": "SUPERSEDED"}` and closing it with code `4409`.

---

## Client Messages

### 1. Authentication Frame (`auth`)
Must be the first message from the client.
```json
{
  "type": "auth",
  "token": "<citizen_jwt_or_bearer_token>",
  "lang": "kn",
  "session_id": "optional-uuid-string"
}
```

### 2. Binary Audio Frames
- **Format**: Raw 16 kHz, 16-bit, mono, little-endian PCM.
- **Chunk Size**: Any size up to `WS_MAX_FRAME_BYTES` (default 65,536 bytes). Recommended frame size is 20 ms to 100 ms (e.g., 640 to 3,200 bytes).

### 3. Control Messages (JSON Text)

#### Interrupt (`interrupt`)
Explicitly signals client barge-in, cancelling any in-flight TTS synthesis or streaming.
```json
{
  "type": "interrupt"
}
```

#### End of Turn (`end_of_turn`)
Explicitly signals end of client speech, forcing VAD utterance processing immediately without waiting for trailing silence.
```json
{
  "type": "end_of_turn"
}
```

#### Change Language (`set_lang`)
Dynamically updates the language for subsequent interactions.
```json
{
  "type": "set_lang",
  "lang": "hi"
}
```

#### Keepalive / Ping (`ping`)
```json
{
  "type": "ping"
}
```

---

## Server Events (JSON Text Only)

All messages emitted by the server are text frames in JSON format. Binary frames from the server are not used.

### 1. `ready`
Sent immediately after successful authentication.
```json
{
  "type": "ready",
  "session_id": "7f8b8941-729f-4318-8742-5f65f12e8790",
  "lang": "kn",
  "sample_rate": 16000
}
```

### 2. `vad_speech_start`
Emitted by the server's Energy VAD when user speech is detected exceeding `VAD_MIN_SPEECH_MS`.
```json
{
  "type": "vad_speech_start"
}
```

### 3. `vad_speech_end`
Emitted when trailing silence exceeds `VAD_SILENCE_MS` or `end_of_turn` is received.
```json
{
  "type": "vad_speech_end"
}
```

### 4. `transcript`
Emitted when STT finishes transcribing the user utterance.
```json
{
  "type": "transcript",
  "text": "What welfare schemes are available?",
  "final": true
}
```

### 5. `assistant_text`
Sent for each sentence chunk of the assistant's reply as soon as it is processed.
```json
{
  "type": "assistant_text",
  "text": "Available government schemes include Senior Citizen Pension and Post-Matric Merit Scholarship.",
  "sentence_index": 0
}
```

### 6. `audio_chunk`
Sent immediately after synthesizing audio for a corresponding sentence chunk.
```json
{
  "type": "audio_chunk",
  "base64": "UklGRi...",
  "sentence_index": 0,
  "format": "audio/wav"
}
```

### 7. `interrupted`
Emitted when client speech (or an `interrupt` control message) cancels an in-flight assistant response.
```json
{
  "type": "interrupted"
}
```

### 8. `turn_complete`
Emitted after all sentences and audio chunks for the turn have finished streaming.
```json
{
  "type": "turn_complete",
  "turn_id": "93b4a20b-f350-4279-8b43-982eb426e2a2",
  "latency_ms": {
    "stt": 120.45,
    "first_text": 235.10,
    "first_audio": 310.82,
    "total": 450.60
  }
}
```

### 9. `application_submitted`
Emitted if the citizen confirmed an application submission during the turn.
```json
{
  "type": "application_submitted",
  "ref_no": "APP-20261123-A1B2C3"
}
```

### 10. `document_verified`
Emitted during an active call when the citizen uploads a document via `POST /api/v1/voice/sessions/{session_id}/documents`.
```json
{
  "type": "document_verified",
  "doc_type": "income",
  "status": "VERIFIED",
  "scheme_code": "HOUSING_SUBSIDY"
}
```
Following this event, the server streams `assistant_text` and `audio_chunk` frames delivering spoken guidance on updated scheme eligibility or missing documentation.

### 11. `pong`
Response to client `ping`.
```json
{
  "type": "pong"
}
```

### 12. `error`
Emitted on errors, rate limit exceeded, or supersession.
```json
{
  "type": "error",
  "code": "AUTH_FAILED | SUPERSEDED | STT_FAILED | RATE_LIMIT_EXCEEDED | INVALID_MESSAGE | INTERNAL",
  "message": "Human-readable description"
}
```

---

## WebSocket Closure Codes

| Code | Meaning |
|---|---|
| `1000` | Normal closure (e.g. idle timeout, max session time). |
| `1009` | Message / frame exceeded `WS_MAX_FRAME_BYTES` (64 KB). |
| `1011` | Server encountered an internal unexpected error. |
| `4401` | Unauthorized (invalid/expired token or query token provided). |
| `4408` | Authentication timeout (no auth message within 5 seconds). |
| `4409` | Session superseded by another connection for the same citizen. |

---

## Example Session Flow

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Server

    Note over Client, Server: WebSocket Connected
    Client->>Server: {"type": "auth", "token": "...", "lang": "en"}
    Server->>Client: {"type": "ready", "session_id": "...", "lang": "en", "sample_rate": 16000}

    Note over Client, Server: User speaks: "What schemes are available?"
    Client->>Server: [Binary PCM Frame (20ms)] ...
    Server->>Client: {"type": "vad_speech_start"}
    Client->>Server: [Binary PCM Frame (20ms)] ...
    Note over Client, Server: User stops speaking (500ms silence)
    Server->>Client: {"type": "vad_speech_end"}

    Server->>Client: {"type": "transcript", "text": "What schemes are available for me?", "final": true}
    Server->>Client: {"type": "assistant_text", "text": "Available schemes are PENSION_SENIOR and RATION_BPL.", "sentence_index": 0}
    Server->>Client: {"type": "audio_chunk", "base64": "...", "sentence_index": 0, "format": "audio/wav"}
    Server->>Client: {"type": "assistant_text", "text": "Next step: Tell me which scheme you would like to apply for.", "sentence_index": 1}
    Server->>Client: {"type": "audio_chunk", "base64": "...", "sentence_index": 1, "format": "audio/wav"}
    Server->>Client: {"type": "turn_complete", "turn_id": "...", "latency_ms": {...}}

    Note over Client, Server: User interrupts assistant during playback
    Client->>Server: {"type": "interrupt"}
    Server->>Client: {"type": "interrupted"}
```
