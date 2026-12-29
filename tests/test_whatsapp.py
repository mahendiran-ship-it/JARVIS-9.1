"""Mocked tests for consent-gated WhatsApp messaging and call previews."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

from actions import send_message as send_message_action
from core import confirm as confirm_gate
from core.action_loader import discover_actions
from modules.whatsapp.call_engine import CallState
from modules.whatsapp.contact_manager import (
    AmbiguousContactError,
    ContactManager,
    ContactNotFoundError,
)
from modules.whatsapp.controller import WhatsAppController
from modules.whatsapp.permission_manager import PendingActionError, PendingActionStore
from modules.whatsapp.speech_engine import SpeechPreviewEngine, SpeechPreviewError
from modules.whatsapp.whatsapp_adapter import (
    WhatsAppCallError,
    WhatsAppDesktopAdapter,
    PersonalWhatsAppCallAdapter,
)


class _FakeSpeechEngine:
    async def synthesize(self, text: str, voice: str, speed: float) -> bytes:
        assert "AI assistant" in text
        assert voice == "en-US-GuyNeural"
        assert speed == 1.0
        return b"mock-mp3"


class _UnsupportedCallAdapter:
    supported = False
    limitation = "Calling is unavailable in this test."

    def start_call(self, contact, spoken_text):
        raise AssertionError("Unsupported adapters must never attempt a call.")


class _SupportedFakeCallAdapter:
    supported = True
    limitation = ""

    def start_call(self, contact, spoken_text):
        return CallState.RINGING.value


class _FailingCallAdapter:
    supported = True
    limitation = ""

    def start_call(self, contact, spoken_text):
        raise WhatsAppCallError("Mock call initiation failure.")


def _controller(tmp_path, open_urls=None, call_adapter=None, speech_engine=None):
    urls = open_urls if open_urls is not None else []
    adapter = WhatsAppDesktopAdapter(
        open_url=lambda url: (urls.append(url) or True)
    )
    controller = WhatsAppController(
        tmp_path / "whatsapp.db",
        message_adapter=adapter,
        call_adapter=call_adapter,
        speech_engine=speech_engine,
    )
    contact = controller.contacts.add_contact("Alex", "+1 (415) 555-0123")
    return controller, contact, urls


def test_contacts_require_international_numbers_and_resolve_ambiguity(tmp_path):
    contacts = ContactManager(tmp_path / "contacts.db")
    with pytest.raises(ValueError, match="country code"):
        contacts.add_contact("Alex", "4155550123")
    contacts.add_contact("Alex", "+14155550123")
    contacts.add_contact("Alex Smith", "+442079460123")

    assert contacts.resolve("Alex").name == "Alex"
    with pytest.raises(AmbiguousContactError):
        contacts.resolve("Al")


def test_contact_resolves_by_exact_saved_phone_number(tmp_path):
    contacts = ContactManager(tmp_path / "contacts.db")
    contact = contacts.add_contact("Alex", "+14155550123")

    assert contacts.resolve("+14155550123") == contact


@pytest.mark.parametrize(
    "phone_query",
    [
        "+1 415 555 0123",
        "+1-415-555-0123",
        "+1 (415) 555-0123",
    ],
)
def test_contact_resolves_by_formatted_exact_saved_phone_number(
    tmp_path, phone_query
):
    contacts = ContactManager(tmp_path / "contacts.db")
    contact = contacts.add_contact("Alex", "+14155550123")

    assert contacts.resolve(phone_query) == contact


@pytest.mark.parametrize(
    "phone_query",
    [
        "+14155550124",
        "+1415555012",
    ],
)
def test_contact_resolution_never_partially_matches_phone_numbers(
    tmp_path, phone_query
):
    contacts = ContactManager(tmp_path / "contacts.db")
    contacts.add_contact("Alex", "+14155550123")

    with pytest.raises(ContactNotFoundError):
        contacts.resolve(phone_query)


@pytest.mark.parametrize(
    "invalid_query",
    [
        "4155550123",
        "+1ABC5550123",
        "+123",
    ],
)
def test_invalid_phone_formats_do_not_resolve_contacts(tmp_path, invalid_query):
    contacts = ContactManager(tmp_path / "contacts.db")
    contacts.add_contact("Alex", "+14155550123")

    with pytest.raises(ContactNotFoundError):
        contacts.resolve(invalid_query)


def test_message_opens_prefilled_chat_only_after_confirmation(tmp_path):
    controller, _, opened_urls = _controller(tmp_path)
    preview = controller.prepare_message("Alex", "Hello, Alex!")

    assert preview["status"] == "waiting_for_confirmation"
    assert opened_urls == []

    result = controller.confirm_message(preview["request_id"])

    assert result["status"] == "prepared"
    assert result["sent"] is False
    assert "wa.me/14155550123" in opened_urls[0]
    assert "Hello%2C%20Alex%21" in opened_urls[0]
    with pytest.raises(PendingActionError):
        controller.confirm_message(preview["request_id"])


def test_cancelled_message_never_opens_chat(tmp_path):
    controller, _, opened_urls = _controller(tmp_path)
    preview = controller.prepare_message("Alex", "Do not send.")

    result = controller.cancel_message(preview["request_id"])

    assert result["status"] == "cancelled"
    assert opened_urls == []
    assert controller.history()[0]["status"] == "cancelled"


def test_message_open_failure_is_reported_and_audited(tmp_path):
    controller = WhatsAppController(
        tmp_path / "whatsapp.db",
        message_adapter=WhatsAppDesktopAdapter(open_url=lambda _url: False),
    )
    controller.contacts.add_contact("Alex", "+14155550123")
    preview = controller.prepare_message("Alex", "Hello.")

    with pytest.raises(RuntimeError, match="Could not open"):
        controller.confirm_message(preview["request_id"])

    event = controller.history()[0]
    assert event["status"] == "failed"
    assert event["error"] is not None
    assert "Could not open" in event["error"]


def test_voice_message_uses_human_confirmation_gate(monkeypatch, tmp_path):
    controller, _, opened_urls = _controller(tmp_path)
    confirmation = {}
    monkeypatch.setattr(confirm_gate, "pending_title", lambda: "")

    def capture_confirmation(**kwargs):
        confirmation.update(kwargs)
        return "[CONFIRMATION_PENDING] awaiting user"

    monkeypatch.setattr(confirm_gate, "request", capture_confirmation)
    result = controller.request_voice_message("Alex", "Exact text.")

    assert result.startswith("[CONFIRMATION_PENDING]")
    assert "Recipient: Alex" in confirmation["detail"]
    assert "Message: Exact text." in confirmation["detail"]
    assert opened_urls == []

    confirmed_result = confirmation["run"]()
    assert "Press Send" in confirmed_result
    assert opened_urls and "Exact%20text." in opened_urls[0]


def test_call_preview_includes_ai_disclosure_and_unsupported_call_fails_closed(tmp_path):
    controller, _, _ = _controller(
        tmp_path,
        call_adapter=_UnsupportedCallAdapter(),
        speech_engine=_FakeSpeechEngine(),
    )
    preview = controller.prepare_call("Alex", "Your appointment is at noon.")

    assert preview["state"] == CallState.WAITING_FOR_CONFIRMATION.value
    assert preview["call_supported"] is False
    assert "AI assistant" in preview["spoken_text"]

    import asyncio
    audio = asyncio.run(controller.synthesize_call_preview(
        preview["request_id"], "en-US-GuyNeural", 1.0
    ))
    assert audio == b"mock-mp3"

    result = controller.confirm_call(preview["request_id"])
    assert result["state"] == CallState.FAILED.value
    assert result["call_initiated"] is False


def test_personal_adapter_exposes_call_state_markers(monkeypatch):
    adapter = PersonalWhatsAppCallAdapter(timeout_seconds=10)
    monkeypatch.setattr(adapter, "_ui_text", lambda _window: "calling alex")
    assert adapter._wait_for_call_ui(object(), 0.01) == "RINGING"

    monkeypatch.setattr(adapter, "_ui_text", lambda _window: "end call mute speaker")
    assert adapter._wait_for_call_ui(object(), 0.01) == "CONNECTED"

    monkeypatch.setattr(adapter, "_ui_text", lambda _window: "call declined")
    assert adapter._wait_for_call_ui(object(), 0.01) == "DECLINED"


def test_call_preview_rejects_an_unavailable_voice_before_creating_a_request(tmp_path):
    controller, _, _ = _controller(tmp_path)

    with pytest.raises(ValueError, match="available preview voices"):
        controller.prepare_call("Alex", "Appointment reminder.", voice="unknown")


def test_supported_fake_call_adapter_follows_states_without_real_call(tmp_path):
    controller, _, _ = _controller(
        tmp_path,
        call_adapter=_SupportedFakeCallAdapter(),
        speech_engine=_FakeSpeechEngine(),
    )
    preview = controller.prepare_call("Alex", "Your meeting starts soon.")

    result = controller.confirm_call(preview["request_id"])
    assert result["state"] == CallState.RINGING.value
    assert result["call_initiated"] is True

    controller.call_engine.update(preview["request_id"], CallState.CONNECTED)
    controller.call_engine.update(preview["request_id"], CallState.SPEAKING)
    assert controller.call_engine.update(
        preview["request_id"], CallState.COMPLETED
    ) == CallState.COMPLETED


def test_call_preview_can_be_cancelled_without_initiating(tmp_path):
    controller, _, _ = _controller(tmp_path)
    preview = controller.prepare_call("Alex", "Please call me back.")

    result = controller.cancel_call(preview["request_id"])

    assert result == {
        "state": CallState.DECLINED.value,
        "call_initiated": False,
    }


def test_call_adapter_failure_is_reported_and_audited(tmp_path):
    controller, _, _ = _controller(
        tmp_path,
        call_adapter=_FailingCallAdapter(),
        speech_engine=_FakeSpeechEngine(),
    )
    preview = controller.prepare_call("Alex", "Your meeting starts soon.")

    result = controller.confirm_call(preview["request_id"])

    assert result["state"] == CallState.FAILED.value
    assert result["call_initiated"] is False
    assert "Mock call initiation failure." in result["error"]
    assert controller.history()[0]["status"] == "failed"


def test_speech_preview_timeout_is_reported(monkeypatch):
    class _SlowSpeechEngine:
        async def synthesize(self, text, rate):
            import asyncio
            await asyncio.sleep(1)
            return b""

    monkeypatch.setattr("modules.whatsapp.speech_engine.SPEECH_TIMEOUT_SECONDS", 0.001)
    engine = SpeechPreviewEngine(engine_factory=lambda _voice: _SlowSpeechEngine())

    import asyncio
    with pytest.raises(SpeechPreviewError, match="timed out"):
        asyncio.run(engine.synthesize("Hello.", "en-US-GuyNeural"))


def test_pending_confirmation_expires_and_cannot_be_reused():
    pending = PendingActionStore(ttl_seconds=0)
    action = pending.create(
        kind="message",
        contact_id="contact",
        contact_name="Alex",
        phone_e164="+14155550123",
        message="Hello",
    )

    with pytest.raises(PendingActionError):
        pending.consume(action.request_id, kind="message")


@pytest.mark.parametrize("platform", ["WhatsApp", "WhatsApp Web", "Whats app", "WA", "wapp"])
def test_send_message_whatsapp_aliases_never_use_legacy_desktop_sender(
    monkeypatch, platform
):
    class _Controller:
        def request_voice_message(self, recipient, message):
            return f"confirmation:{recipient}:{message}"

    class _Player:
        whatsapp_controller = _Controller()

    monkeypatch.setattr(send_message_action, "_PYAUTOGUI", False)
    result = send_message_action.send_message(
        {
            "receiver": "Alex",
            "message_text": "Hello",
            "platform": platform,
        },
        player=_Player(),
    )

    assert result == "confirmation:Alex:Hello"


def test_whatsapp_call_preview_action_is_discovered():
    registry = discover_actions(BASE / "actions", logger=lambda _message: None)

    assert registry.has("whatsapp_call_preview")
