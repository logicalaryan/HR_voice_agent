"""Remove immediate duplicate final STT events before they reach Gemini."""

import re
import time

from pipecat.frames.frames import TranscriptionFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor


class DuplicateTranscriptGuard(FrameProcessor):
    """Drop the same finalized transcript received twice in a short window."""

    def __init__(self, duplicate_window_seconds: float = 3.0):
        super().__init__()
        self._duplicate_window_seconds = duplicate_window_seconds
        self._last_text = ""
        self._last_time = 0.0

    @staticmethod
    def _normalize(text: str) -> str:
        return re.sub(r"\s+", " ", text.strip().lower())

    async def process_frame(self, frame, direction: FrameDirection):
        if (
            direction == FrameDirection.DOWNSTREAM
            and isinstance(frame, TranscriptionFrame)
            and frame.finalized
            and frame.text.strip()
        ):
            normalized = self._normalize(frame.text)
            now = time.monotonic()
            is_duplicate = (
                normalized == self._last_text
                and now - self._last_time <= self._duplicate_window_seconds
            )
            self._last_text = normalized
            self._last_time = now
            if is_duplicate:
                return

        await self.push_frame(frame, direction)
