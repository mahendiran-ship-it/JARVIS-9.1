"""Audio preview using JARVIS's existing Edge TTS engine."""

from __future__ import annotations

import asyncio
from typing import Callable


VOICE_OPTIONS = (
    "en-US-GuyNeural",
    "en-US-JennyNeural",
    "en-GB-RyanNeural",
)
SPEECH_TIMEOUT_SECONDS = 30.0


class SpeechPreviewError(RuntimeError):
    """Raised when a speech preview cannot be generated."""


class SpeechPreviewEngine:
    def __init__(self, engine_factory: Callable | None = None):
        self._engine_factory = engine_factory

    async def synthesize(
        self,
        text: str,
        voice: str,
        speed: float = 1.0,
    ) -> bytes:
        if not text.strip():
            raise ValueError("Speech preview text cannot be empty.")
        if voice not in VOICE_OPTIONS:
            raise ValueError("Choose one of the available preview voices.")
        if not 0.5 <= speed <= 1.5:
            raise ValueError("Speech speed must be between 0.5 and 1.5.")

        if self._engine_factory is None:
            from core.tts import EdgeTTSEngine
            engine_factory = EdgeTTSEngine
        else:
            engine_factory = self._engine_factory

        rate = f"{round((speed - 1.0) * 100):+d}%"
        try:
            audio = await asyncio.wait_for(
                engine_factory(voice).synthesize(text, rate=rate),
                timeout=SPEECH_TIMEOUT_SECONDS,
            )
        except ImportError as exc:
            raise SpeechPreviewError(
                "Edge TTS is not installed. Enable the Edge TTS engine in JARVIS setup "
                "or install the existing optional edge-tts provider."
            ) from exc
        except TimeoutError as exc:
            raise SpeechPreviewError(
                f"Speech preview timed out after {SPEECH_TIMEOUT_SECONDS:g} seconds."
            ) from exc
        except Exception as exc:
            raise SpeechPreviewError(f"Speech preview failed: {exc}") from exc
        if not audio:
            raise SpeechPreviewError("The speech provider returned no audio.")
        return audio
