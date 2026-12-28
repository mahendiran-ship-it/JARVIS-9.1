"""Supported WhatsApp entry points with no session or UI automation."""

from __future__ import annotations

import webbrowser
from dataclasses import dataclass
from typing import Callable, Protocol
from urllib.parse import quote

from .contact_manager import Contact


@dataclass(frozen=True)
class MessagePreparation:
    status: str
    detail: str
    url: str


class WhatsAppCallError(RuntimeError):
    """Raised when an outbound calling adapter cannot complete an operation."""


class WhatsAppCallUnsupported(WhatsAppCallError):
    """Raised when no supported calling adapter is configured."""


class WhatsAppCallAdapter(Protocol):
    @property
    def supported(self) -> bool: ...

    @property
    def limitation(self) -> str: ...

    def start_call(self, contact: Contact, spoken_text: str) -> str: ...


class WhatsAppDesktopAdapter:
    """Open an official click-to-chat URL; leave final sending to the user."""

    def __init__(self, open_url: Callable[[str], bool] | None = None):
        self._open_url = open_url or (lambda url: webbrowser.open(url, new=2))

    @staticmethod
    def build_url(contact: Contact, message: str) -> str:
        digits = contact.phone_e164[1:]
        return f"https://wa.me/{digits}?text={quote(message, safe='')}"

    def prepare_message(self, contact: Contact, message: str) -> MessagePreparation:
        url = self.build_url(contact, message)
        if not self._open_url(url):
            raise RuntimeError("Could not open the WhatsApp click-to-chat link.")
        return MessagePreparation(
            status="prepared",
            detail=(
                "The WhatsApp chat opened with the approved text prefilled. "
                "Press Send in WhatsApp to send it; JARVIS cannot verify delivery."
            ),
            url=url,
        )

    def status(self) -> dict[str, object]:
        desktop_running: bool | None = None
        try:
            import psutil
        except ImportError:
            pass
        else:
            desktop_running = False
            for process in psutil.process_iter(["name"]):
                try:
                    name = (process.info.get("name") or "").casefold()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
                if "whatsapp" in name:
                    desktop_running = True
                    break
        return {
            "mode": "click_to_chat",
            "desktop_running": desktop_running,
            "authenticated": None,
            "connected": False,
            "details": (
                "Login and message delivery cannot be verified through personal WhatsApp. "
                "JARVIS opens an official click-to-chat link and never presses Send."
            ),
        }


class UnsupportedWhatsAppCallAdapter:
    supported = False
    limitation = (
        "Personal WhatsApp Desktop has no supported public call-control or call-audio API. "
        "The official Calling API requires an eligible WhatsApp Business Cloud API number "
        "and WebRTC/SIP signaling; no such adapter is configured."
    )

    def start_call(self, contact: Contact, spoken_text: str) -> str:
        raise WhatsAppCallUnsupported(self.limitation)
