"""Short-lived, one-use confirmation records for outbound WhatsApp actions."""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass


class PendingActionError(RuntimeError):
    """Raised when a pending action is absent, expired, or already consumed."""


@dataclass(frozen=True)
class PendingAction:
    request_id: str
    kind: str
    contact_id: str
    contact_name: str
    phone_e164: str
    message: str
    spoken_text: str
    voice: str
    created_at: float
    expires_at: float


class PendingActionStore:
    def __init__(self, ttl_seconds: float = 90.0):
        self.ttl_seconds = ttl_seconds
        self._actions: dict[str, PendingAction] = {}
        self._lock = threading.Lock()

    def _discard_expired(self, now: float) -> None:
        expired = [
            request_id for request_id, action in self._actions.items()
            if action.expires_at <= now
        ]
        for request_id in expired:
            self._actions.pop(request_id, None)

    def create(
        self,
        *,
        kind: str,
        contact_id: str,
        contact_name: str,
        phone_e164: str,
        message: str,
        spoken_text: str = "",
        voice: str = "",
    ) -> PendingAction:
        if kind not in {"message", "call"}:
            raise ValueError("Unsupported pending WhatsApp action.")
        now = time.monotonic()
        action = PendingAction(
            request_id=secrets.token_urlsafe(24),
            kind=kind,
            contact_id=contact_id,
            contact_name=contact_name,
            phone_e164=phone_e164,
            message=message,
            spoken_text=spoken_text,
            voice=voice,
            created_at=now,
            expires_at=now + self.ttl_seconds,
        )
        with self._lock:
            self._discard_expired(now)
            self._actions[action.request_id] = action
        return action

    def get(self, request_id: str, *, kind: str | None = None) -> PendingAction:
        now = time.monotonic()
        with self._lock:
            self._discard_expired(now)
            action = self._actions.get(request_id)
            if action is None or (kind and action.kind != kind):
                raise PendingActionError("The WhatsApp preview expired or was already used.")
            return action

    def consume(self, request_id: str, *, kind: str) -> PendingAction:
        now = time.monotonic()
        with self._lock:
            self._discard_expired(now)
            action = self._actions.get(request_id)
            if action is None or action.kind != kind:
                raise PendingActionError("The WhatsApp preview expired or was already used.")
            self._actions.pop(request_id)
            return action

    def cancel(self, request_id: str, *, kind: str) -> PendingAction:
        return self.consume(request_id, kind=kind)
