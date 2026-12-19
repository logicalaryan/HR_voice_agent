"""Voice-pipeline latency measurement and JSONL storage."""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from loguru import logger
from pipecat.frames.frames import (
    LLMFullResponseStartFrame,
    TTSAudioRawFrame,
    TranscriptionFinalizedFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor


LATENCY_PATH = Path(__file__).resolve().parent / "latency.jsonl"


class LatencyProbe(FrameProcessor):
    """Log important voice-pipeline timing events and save them as JSONL."""

    def __init__(self, stage: str, timings: dict[str, object], session_id: str):
        super().__init__()
        self._stage = stage
        self._timings = timings
        self._session_id = session_id
        self._timings.setdefault("session_started", time.perf_counter())

    def _record(
        self, event: str, now: float, started_at: float | None = None
    ) -> None:
        duration_ms = None if started_at is None else round((now - started_at) * 1000, 2)
        session_started = self._timings["session_started"]
        record = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "session_id": self._session_id,
            "turn_id": self._timings.get("turn_id"),
            "event": event,
            "duration_ms": duration_ms,
            "elapsed_session_ms": round((now - session_started) * 1000, 2),
            "status": "observed",
        }
        with LATENCY_PATH.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record) + "\n")
        suffix = f" ({duration_ms}ms)" if duration_ms is not None else ""
        logger.info(f"LATENCY {event}{suffix}")

    async def process_frame(self, frame, direction: FrameDirection):
        now = time.perf_counter()
        if self._stage == "turn" and isinstance(frame, UserStoppedSpeakingFrame):
            self._timings["turn_id"] = int(self._timings.get("turn_id", 0)) + 1
            self._timings.pop("stt_final", None)
            self._timings.pop("llm_first", None)
            self._timings["tts_recorded"] = False
            self._timings["user_stopped"] = now
            self._record("user_stopped", now)
        elif (
            self._stage == "stt"
            and isinstance(frame, TranscriptionFinalizedFrame)
            and self._timings.get("stt_final") is None
        ):
            self._timings["stt_failure_count"] = 0
            self._timings["stt_final"] = now
            self._record("stt_final", now, self._timings.get("user_stopped"))
        elif (
            self._stage == "llm"
            and isinstance(frame, LLMFullResponseStartFrame)
            and self._timings.get("llm_first") is None
        ):
            self._timings["llm_first"] = now
            self._record("llm_first", now, self._timings.get("stt_final"))
        elif (
            self._stage == "tts"
            and isinstance(frame, TTSAudioRawFrame)
            and not self._timings.get("tts_recorded", False)
        ):
            self._timings["tts_recorded"] = True
            self._record("tts_first", now, self._timings.get("llm_first"))

        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)


def new_session_id() -> str:
    return str(uuid4())
