"""Windows virtual-audio routing for personal WhatsApp calls."""

from __future__ import annotations

from dataclasses import dataclass
import platform

import numpy as np


@dataclass(frozen=True)
class AudioRoute:
    name: str
    device_index: int | None
    available: bool
    detail: str


class AudioBridgeUnavailable(RuntimeError):
    """Raised when no safe virtual-audio route is available."""


def list_output_devices() -> list[str]:
    if platform.system() != "Windows":
        return []
    try:
        import sounddevice as sd
    except ImportError:
        return []
    result: list[str] = []
    try:
        for device in sd.query_devices():
            if device.get("max_output_channels", 0) > 0:
                name = str(device.get("name") or "").strip()
                if name:
                    result.append(name)
    except Exception:
        return []
    return result


def find_virtual_routes() -> list[AudioRoute]:
    keywords = (
        "cable",
        "voicemeeter",
        "virtual",
        "blackhole",
        "vb-audio",
    )
    routes: list[AudioRoute] = []
    try:
        import sounddevice as sd
    except ImportError:
        return routes
    try:
        devices = list(sd.query_devices())
    except Exception:
        devices = []
    for index, device in enumerate(devices):
        if device.get("max_output_channels", 0) <= 0:
            continue
        name = str(device.get("name") or "").strip()
        lowered = name.casefold()
        if any(keyword in lowered for keyword in keywords):
            routes.append(
                AudioRoute(
                    name=name,
                    device_index=index,
                    available=True,
                    detail=(
                        "JARVIS can play generated speech to this output. "
                        "Set WhatsApp's microphone to the matching virtual input."
                    ),
                )
            )
    return routes


def resolve_output_device(name: str) -> int | None:
    name = str(name or "").strip()
    if not name:
        return None
    try:
        import sounddevice as sd
        devices = list(sd.query_devices())
    except Exception:
        raise AudioBridgeUnavailable("Sound devices could not be queried.")
    lowered = name.casefold()
    for index, device in enumerate(devices):
        if device.get("max_output_channels", 0) <= 0:
            continue
        if str(device.get("name") or "").strip().casefold() == lowered:
            return index
    raise AudioBridgeUnavailable(
        f"The configured WhatsApp audio output device '{name}' is unavailable."
    )


def play_to_device(audio_bytes: bytes, output_device_name: str = "") -> None:
    if platform.system() != "Windows":
        raise AudioBridgeUnavailable("Personal WhatsApp call audio routing is Windows-only.")
    try:
        import miniaudio
        import sounddevice as sd
    except ImportError as exc:
        raise AudioBridgeUnavailable(
            "The existing sounddevice/miniaudio audio packages are unavailable."
        ) from exc
    if not audio_bytes:
        raise AudioBridgeUnavailable("No generated speech audio was available.")

    try:
        decoded = miniaudio.decode(
            audio_bytes,
            output_format=miniaudio.SampleFormat.FLOAT32,
            nchannels=1,
        )
        samples = np.array(decoded.samples, dtype=np.float32)
    except Exception as exc:
        raise AudioBridgeUnavailable(f"Could not decode the generated speech: {exc}") from exc

    try:
        device = resolve_output_device(output_device_name)
        sd.play(samples, decoded.sample_rate, device=device)
        sd.wait()
    except Exception as exc:
        raise AudioBridgeUnavailable(
            f"Could not route generated speech to the selected output device: {exc}"
        ) from exc
