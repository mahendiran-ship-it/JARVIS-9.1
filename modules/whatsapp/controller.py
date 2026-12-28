"""Application-facing coordinator for the WhatsApp module."""

from __future__ import annotations

import importlib.util
import asyncio
import platform
from pathlib import Path

from .call_engine import CallEngine, CallState
from .contact_manager import ContactManager
from .message_engine import MessageEngine
from .permission_manager import PendingActionError, PendingActionStore
from .speech_engine import VOICE_OPTIONS, SpeechPreviewEngine
from .whatsapp_adapter import (
    UnsupportedWhatsAppCallAdapter,
    WhatsAppCallAdapter,
    WhatsAppCallError,
    WhatsAppCallUnsupported,
    WhatsAppDesktopAdapter,
    PersonalWhatsAppCallAdapter,
)

CALL_DISCLOSURE = (
    "Hello, this is JARVIS, an AI assistant. I am preparing to share a message "
    "on behalf of the user."
)
DEFAULT_PREVIEW_VOICE = "en-US-GuyNeural"


class WhatsAppController:
    def __init__(
        self,
        database_path: Path,
        *,
        message_adapter: WhatsAppDesktopAdapter | None = None,
        call_adapter: WhatsAppCallAdapter | None = None,
        speech_engine: SpeechPreviewEngine | None = None,
    ):
        self.contacts = ContactManager(database_path)
        self.pending = PendingActionStore()
        self.message_engine = MessageEngine(
            self.contacts,
            self.pending,
            message_adapter or WhatsAppDesktopAdapter(),
        )
        if call_adapter is not None:
            selected_call_adapter = call_adapter
        else:
            try:
                from memory.config_manager import get_whatsapp_call_output_device
                call_output = get_whatsapp_call_output_device()
            except Exception:
                call_output = ""
            if platform.system() == "Windows":
                selected_call_adapter = PersonalWhatsAppCallAdapter(
                    output_device_name=call_output
                )
            else:
                selected_call_adapter = UnsupportedWhatsAppCallAdapter()
        self.call_engine = CallEngine(selected_call_adapter)
        self.speech_engine = speech_engine or SpeechPreviewEngine()

    def status(self) -> dict:
        try:
            from memory.config_manager import get_whatsapp_call_output_device
            configured_output = get_whatsapp_call_output_device()
        except Exception:
            configured_output = ""
        try:
            from .audio_bridge import find_virtual_routes, list_output_devices
            virtual_routes = [
                {
                    "name": route.name,
                    "available": route.available,
                    "detail": route.detail,
                }
                for route in find_virtual_routes()
            ]
            output_devices = list_output_devices()
        except Exception:
            virtual_routes = []
            output_devices = []
        return {
            "messaging": self.message_engine.adapter.status(),
            "calling": {
                "supported": self.call_engine.adapter.supported,
                "details": self.call_engine.adapter.limitation,
                "mode": "preview_only" if not self.call_engine.adapter.supported else "adapter",
            },
            "speech_preview": {
                "provider": "Edge TTS",
                "available": importlib.util.find_spec("edge_tts") is not None,
                "voices": list(VOICE_OPTIONS),
                "default_voice": DEFAULT_PREVIEW_VOICE,
                "speed_min": 0.5,
                "speed_max": 1.5,
            },
            "audio_routing": {
                "configured_output": configured_output,
                "output_devices": output_devices,
                "virtual_routes": virtual_routes,
                "requirement": (
                    "Install and configure a virtual audio cable or Voicemeeter. "
                    "Choose its output here and set WhatsApp Desktop's microphone "
                    "to the matching virtual input."
                ),
            },
        }

    def prepare_message(self, recipient: str, message: str) -> dict:
        return self.message_engine.prepare(recipient, message)

    def confirm_message(self, request_id: str) -> dict:
        return self.message_engine.confirm(request_id)

    def cancel_message(self, request_id: str) -> dict:
        return self.message_engine.cancel(request_id)

    def request_voice_message(self, recipient: str, message: str) -> str:
        from core import confirm as confirm_gate

        preview = self.prepare_message(recipient, message)
        request_id = preview["request_id"]
        if confirm_gate.pending_title():
            self.cancel_message(request_id)
            return "Another confirmation is already waiting. The WhatsApp message was not opened."

        detail = (
            f"Recipient: {preview['recipient']} ({preview['phone']})\n"
            "Action: WhatsApp message (opens a prefilled chat; user presses Send)\n"
            f"Message: {preview['message']}\n"
            "Delivery: Not sent or verified by JARVIS."
        )
        response = confirm_gate.request(
            key=f"whatsapp.message.{request_id}",
            title="Confirm WhatsApp message",
            detail=detail,
            run=lambda: self.confirm_message(request_id)["detail"],
        )
        if not response.startswith("[CONFIRMATION_PENDING]"):
            self.cancel_message(request_id)
        return response

    def prepare_call(
        self,
        recipient: str,
        message: str,
        voice: str = DEFAULT_PREVIEW_VOICE,
    ) -> dict:
        message = str(message or "").strip()
        if not message:
            raise ValueError("Call message cannot be empty.")
        if len(message) > 2000:
            raise ValueError("Call message cannot exceed 2000 characters.")
        if voice not in VOICE_OPTIONS:
            raise ValueError("Choose one of the available preview voices.")
        contact = self.contacts.resolve(recipient)
        spoken_text = f"{CALL_DISCLOSURE}\n{message}"
        action = self.pending.create(
            kind="call",
            contact_id=contact.contact_id,
            contact_name=contact.name,
            phone_e164=contact.phone_e164,
            message=message,
            spoken_text=spoken_text,
            voice=voice,
        )
        state = self.call_engine.prepare(action.request_id)
        self.contacts.record_communication(
            contact.contact_id, "call", state.value.lower()
        )
        return {
            "request_id": action.request_id,
            "recipient": contact.name,
            "phone": contact.phone_e164,
            "action": "WhatsApp voice call preview",
            "message": message,
            "spoken_text": spoken_text,
            "voice": voice,
            "state": state.value,
            "call_supported": self.call_engine.adapter.supported,
            "limitation": self.call_engine.adapter.limitation,
        }

    async def synthesize_call_preview(
        self,
        request_id: str,
        voice: str,
        speed: float,
    ) -> bytes:
        action = self.pending.get(request_id, kind="call")
        if voice != action.voice:
            raise ValueError("Voice selection differs from the prepared call preview.")
        return await self.speech_engine.synthesize(action.spoken_text, voice, speed)

    def confirm_call(self, request_id: str) -> dict:
        action = self.pending.consume(request_id, kind="call")
        contact = self.contacts.get_contact(action.contact_id)
        if contact is None:
            self.call_engine.update(request_id, CallState.FAILED)
            self.contacts.record_communication(
                action.contact_id, "call", "failed", "Saved contact was removed."
            )
            raise PendingActionError("The saved recipient no longer exists.")
        try:
            state = self.call_engine.confirm(
                request_id, contact, action.spoken_text
            )
        except WhatsAppCallUnsupported as exc:
            self.contacts.record_communication(
                contact.contact_id, "call", CallState.FAILED.value.lower(), str(exc)
            )
            return {
                "state": CallState.FAILED.value,
                "call_initiated": False,
                "error": str(exc),
            }
        except WhatsAppCallError as exc:
            self.contacts.record_communication(
                contact.contact_id, "call", CallState.FAILED.value.lower(), str(exc)
            )
            return {
                "state": CallState.FAILED.value,
                "call_initiated": False,
                "error": str(exc),
            }
        except Exception as exc:
            self.contacts.record_communication(
                contact.contact_id, "call", CallState.FAILED.value.lower(), str(exc)
            )
            raise
        speech_delivered = False
        audio_error = None
        if state in {CallState.RINGING, CallState.CONNECTED}:
            try:
                audio = asyncio.run(
                    self.speech_engine.synthesize(
                        action.spoken_text,
                        action.voice,
                        1.0,
                    )
                )
                deliver_speech = getattr(
                    self.call_engine.adapter,
                    "deliver_speech",
                    None,
                )
                if state == CallState.CONNECTED and deliver_speech is not None:
                    deliver_speech(audio)
                    self.call_engine.update(request_id, CallState.SPEAKING)
                    state = CallState.SPEAKING
                    speech_delivered = True
            except Exception as exc:
                audio_error = str(exc)
                if state == CallState.CONNECTED:
                    self.call_engine.update(request_id, CallState.FAILED)
                    state = CallState.FAILED
        self.contacts.record_communication(
            contact.contact_id, "call", state.value.lower()
        )
        return {
            "state": state.value,
            "call_initiated": state in {
                CallState.RINGING,
                CallState.CONNECTED,
                CallState.SPEAKING,
            },
            "speech_delivered": speech_delivered,
            "error": audio_error,
        }

    def cancel_call(self, request_id: str) -> dict:
        action = self.pending.cancel(request_id, kind="call")
        state = self.call_engine.cancel(request_id)
        self.contacts.record_communication(
            action.contact_id, "call", state.value.lower()
        )
        return {"state": state.value, "call_initiated": False}

    def history(self, limit: int = 20) -> list[dict]:
        return self.contacts.recent_history(limit)
