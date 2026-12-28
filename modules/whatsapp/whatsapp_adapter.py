"""Supported WhatsApp entry points with no session or UI automation."""

from __future__ import annotations

import webbrowser
from dataclasses import dataclass
from typing import Callable, Protocol
from urllib.parse import quote
import platform
import subprocess
import time

try:
    import pyautogui
    import pyperclip
    _PYAUTOGUI_AVAILABLE = True
except ImportError:
    pyautogui = None
    pyperclip = None
    _PYAUTOGUI_AVAILABLE = False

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
    def deliver_speech(self, audio_bytes: bytes) -> None: ...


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

    def deliver_speech(self, audio_bytes: bytes) -> None:
        raise WhatsAppCallUnsupported(self.limitation)


class PersonalWhatsAppCallAdapter:
    """Windows UI automation for personal WhatsApp Desktop."""

    def __init__(self, output_device_name: str = "", timeout_seconds: float = 45.0):
        self.output_device_name = str(output_device_name or "").strip()
        self.timeout_seconds = max(10.0, float(timeout_seconds))

    @property
    def supported(self) -> bool:
        return (
            platform.system() == "Windows"
            and _PYAUTOGUI_AVAILABLE
        )

    @property
    def limitation(self) -> str:
        if platform.system() != "Windows":
            return "Personal WhatsApp Desktop call automation is implemented for Windows only."
        if not _PYAUTOGUI_AVAILABLE:
            return "PyAutoGUI and pyperclip are required for personal WhatsApp UI automation."
        return (
            "Unofficial personal WhatsApp Desktop UI automation. JARVIS can activate the "
            "call button after confirmation, but connection and call end states depend on "
            "visible WhatsApp UI and are not officially verifiable."
        )

    def _paste(self, text: str) -> None:
        pyperclip.copy(str(text))
        time.sleep(0.12)
        pyautogui.hotkey("ctrl", "v")

    def _launch_whatsapp(self) -> bool:
        try:
            from actions.open_app import _launch_windows
            result = _launch_windows("WhatsApp", "WhatsApp")
            if result is True:
                time.sleep(3.0)
                return True
        except Exception:
            pass
        try:
            subprocess.Popen(
                ["explorer.exe", "shell:AppsFolder"],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:
            pass
        return False

    def _find_window(self, timeout_seconds: float = 12.0):
        try:
            from pywinauto import Desktop
        except ImportError as exc:
            raise WhatsAppCallError(
                "pywinauto is required for personal WhatsApp Desktop call automation."
            ) from exc

        deadline = time.monotonic() + timeout_seconds
        desktop = Desktop(backend="uia")
        while time.monotonic() < deadline:
            try:
                for window in desktop.windows():
                    title = str(window.window_text() or "")
                    process_name = ""
                    try:
                        process_name = str(window.process_id())
                    except Exception:
                        pass
                    if "whatsapp" in title.casefold():
                        try:
                            window.set_focus()
                        except Exception:
                            pass
                        return window
            except Exception:
                pass
            time.sleep(0.25)
        raise WhatsAppCallError("WhatsApp Desktop could not be opened or identified.")

    def _search_contact(self, window, contact_name: str) -> None:
        window.set_focus()
        pyautogui.hotkey("ctrl", "f")
        time.sleep(0.45)
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.10)
        pyautogui.press("backspace")
        time.sleep(0.10)
        self._paste(contact_name)
        time.sleep(1.0)
        pyautogui.press("enter")
        time.sleep(1.2)

    def _find_call_control(self, window):
        try:
            descendants = window.descendants()
        except Exception:
            descendants = []
        for control in descendants:
            try:
                name = str(control.element_info.name or "").strip().casefold()
                automation_id = str(control.element_info.control_id or "").strip().casefold()
                name_and_id = f"{name} {automation_id}"
            except Exception:
                continue
            if "video" in name_and_id or "camera" in name_and_id:
                continue
            if any(token in name_and_id for token in (
                "voice call",
                "audio call",
                "call",
            )):
                return control
        return None

    def _ui_text(self, window) -> str:
        try:
            parts = []
            for control in window.descendants():
                try:
                    name = str(control.element_info.name or "").strip()
                    if name:
                        parts.append(name)
                except Exception:
                    continue
            return " | ".join(parts).casefold()
        except Exception:
            return ""

    def _wait_for_call_ui(self, window, timeout_seconds: float) -> str:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            text = self._ui_text(window)
            if any(marker in text for marker in (
                "declined",
                "call ended",
                "call declined",
            )):
                return "DECLINED"
            if any(marker in text for marker in (
                "ringing",
                "calling",
            )):
                return "RINGING"
            if any(marker in text for marker in (
                "mute",
                "speaker",
                "end call",
            )) and "voice call" not in text:
                return "CONNECTED"
            time.sleep(0.30)
        return "RINGING"

    def start_call(self, contact: Contact, spoken_text: str) -> str:
        if not self.supported:
            raise WhatsAppCallUnsupported(self.limitation)
        if not _PYAUTOGUI_AVAILABLE:
            raise WhatsAppCallUnsupported(self.limitation)

        if not self._launch_whatsapp():
            raise WhatsAppCallError(
                "WhatsApp Desktop could not be launched. Verify the app is installed and logged in."
            )
        window = self._find_window(timeout_seconds=12.0)
        self._search_contact(window, contact.name)
        call_control = self._find_call_control(window)
        if call_control is None:
            raise WhatsAppCallError(
                "Could not locate the WhatsApp voice-call control for the selected contact."
            )
        try:
            call_control.click_input()
        except Exception as exc:
            raise WhatsAppCallError(
                f"Could not activate the WhatsApp voice-call control: {exc}"
            ) from exc

        return self._wait_for_call_ui(
            window,
            timeout_seconds=min(12.0, self.timeout_seconds),
        )

    def deliver_speech(self, audio_bytes: bytes) -> None:
        from .audio_bridge import (
            AudioBridgeUnavailable,
            find_virtual_routes,
            play_to_device,
        )
        if not self.output_device_name:
            routes = find_virtual_routes()
            if len(routes) == 1:
                self.output_device_name = routes[0].name
            elif not routes:
                raise AudioBridgeUnavailable(
                    "No virtual microphone output route was found. Install/configure "
                    "VB-CABLE or Voicemeeter, set WhatsApp to the matching microphone, "
                    "and select it in JARVIS audio settings."
                )
            else:
                raise AudioBridgeUnavailable(
                    "Multiple virtual audio routes were found. Select the WhatsApp "
                    "microphone route in JARVIS audio settings."
                )
        play_to_device(audio_bytes, self.output_device_name)
