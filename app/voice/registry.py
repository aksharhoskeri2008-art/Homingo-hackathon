from __future__ import annotations

import logging
from typing import Any, Protocol, runtime_checkable

logger = logging.getLogger(__name__)


@runtime_checkable
class VoiceSessionProtocol(Protocol):
    """Protocol for active voice session pushing events and synthesized speech chunks."""

    async def send_event(self, event: dict[str, Any]) -> None:
        ...

    async def push_voice_message(self, text: str) -> None:
        ...


_ACTIVE_VOICE_REGISTRY: dict[str, Any] = {}


def register_active_voice_session(session_id: str, handler: Any) -> None:
    """Register active voice WebSocket handler for push notifications."""
    _ACTIVE_VOICE_REGISTRY[session_id] = handler


def unregister_active_voice_session(session_id: str) -> None:
    """Unregister active voice WebSocket handler."""
    _ACTIVE_VOICE_REGISTRY.pop(session_id, None)


def get_active_voice_session(session_id: str) -> Any | None:
    """Get registered active voice session by session_id."""
    return _ACTIVE_VOICE_REGISTRY.get(session_id)
