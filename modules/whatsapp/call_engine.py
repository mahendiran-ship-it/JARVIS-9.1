"""Fail-closed WhatsApp call state machine."""

from __future__ import annotations

from enum import Enum

from .contact_manager import Contact
from .whatsapp_adapter import (
    WhatsAppCallAdapter,
    WhatsAppCallError,
    WhatsAppCallUnsupported,
)


class CallState(str, Enum):
    IDLE = "IDLE"
    PREPARING = "PREPARING"
    WAITING_FOR_CONFIRMATION = "WAITING_FOR_CONFIRMATION"
    INITIATING = "INITIATING"
    RINGING = "RINGING"
    CONNECTED = "CONNECTED"
    SPEAKING = "SPEAKING"
    COMPLETED = "COMPLETED"
    DECLINED = "DECLINED"
    NO_ANSWER = "NO_ANSWER"
    FAILED = "FAILED"


_ALLOWED_TRANSITIONS = {
    CallState.IDLE: {CallState.PREPARING},
    CallState.PREPARING: {CallState.WAITING_FOR_CONFIRMATION, CallState.FAILED},
    CallState.WAITING_FOR_CONFIRMATION: {
        CallState.INITIATING, CallState.DECLINED, CallState.FAILED,
    },
    CallState.INITIATING: {
        CallState.RINGING,
        CallState.CONNECTED,
        CallState.DECLINED,
        CallState.NO_ANSWER,
        CallState.FAILED,
    },
    CallState.RINGING: {
        CallState.CONNECTED, CallState.DECLINED, CallState.NO_ANSWER, CallState.FAILED,
    },
    CallState.CONNECTED: {CallState.SPEAKING, CallState.COMPLETED, CallState.FAILED},
    CallState.SPEAKING: {CallState.COMPLETED, CallState.FAILED},
    CallState.COMPLETED: {CallState.PREPARING},
    CallState.DECLINED: {CallState.PREPARING},
    CallState.NO_ANSWER: {CallState.PREPARING},
    CallState.FAILED: {CallState.PREPARING},
}


class CallEngine:
    def __init__(self, adapter: WhatsAppCallAdapter):
        self.adapter = adapter
        self._states: dict[str, CallState] = {}

    def _transition(self, request_id: str, next_state: CallState) -> None:
        current = self._states.get(request_id, CallState.IDLE)
        if next_state not in _ALLOWED_TRANSITIONS[current]:
            raise ValueError(f"Invalid WhatsApp call transition: {current.value} -> {next_state.value}.")
        self._states[request_id] = next_state

    def prepare(self, request_id: str) -> CallState:
        self._transition(request_id, CallState.PREPARING)
        self._transition(request_id, CallState.WAITING_FOR_CONFIRMATION)
        return self._states[request_id]

    def cancel(self, request_id: str) -> CallState:
        self._transition(request_id, CallState.DECLINED)
        return self._states[request_id]

    def confirm(self, request_id: str, contact: Contact, spoken_text: str) -> CallState:
        if not self.adapter.supported:
            self._transition(request_id, CallState.FAILED)
            raise WhatsAppCallUnsupported(self.adapter.limitation)
        self._transition(request_id, CallState.INITIATING)
        try:
            result = self.adapter.start_call(contact, spoken_text)
        except Exception:
            self._transition(request_id, CallState.FAILED)
            raise
        if result == CallState.RINGING.value:
            self._transition(request_id, CallState.RINGING)
        elif result == CallState.CONNECTED.value:
            self._transition(request_id, CallState.CONNECTED)
        elif result == CallState.DECLINED.value:
            self._transition(request_id, CallState.DECLINED)
        elif result == CallState.NO_ANSWER.value:
            self._transition(request_id, CallState.NO_ANSWER)
        else:
            self._transition(request_id, CallState.FAILED)
            raise WhatsAppCallError(f"Unsupported call adapter result: {result}")
        return self._states[request_id]

    def update(self, request_id: str, next_state: CallState) -> CallState:
        self._transition(request_id, next_state)
        return self._states[request_id]

    def state(self, request_id: str) -> CallState:
        return self._states.get(request_id, CallState.IDLE)
