"""Pipecat metrics observers and JSONL storage for voice latency."""

import json
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from loguru import logger
from pipecat.observers.service_metrics_observer import ServiceMetricsObserver
from pipecat.observers.user_bot_latency_observer import UserBotLatencyObserver


LATENCY_PATH = Path(__file__).resolve().parent / "latency.jsonl"


class PipecatMetricsLogger:
    """Persist Pipecat's built-in service and turn metrics."""

    def __init__(self, session_id: str):
        self._session_id = session_id
        self._queue: asyncio.Queue[dict | None] = asyncio.Queue()
        self._writer_task: asyncio.Task | None = None
        self._closed = False
        self.service_metrics = ServiceMetricsObserver()
        self.turn_latency = UserBotLatencyObserver()

        @self.service_metrics.event_handler("on_service_latency")
        async def on_service_latency(observer, record):
            await self._enqueue(
                event=f"service_{record.kind}",
                details=record.model_dump(mode="json"),
            )

        @self.service_metrics.event_handler("on_service_usage")
        async def on_service_usage(observer, record):
            await self._enqueue(
                event=f"usage_{record.kind}",
                details=record.model_dump(mode="json"),
            )

        @self.turn_latency.event_handler("on_latency_measured")
        async def on_latency_measured(observer, latency_seconds):
            await self._enqueue(
                event="user_to_bot_latency",
                duration_ms=round(latency_seconds * 1000, 2),
            )

        @self.turn_latency.event_handler("on_first_bot_speech_latency")
        async def on_first_bot_speech_latency(observer, latency_seconds):
            await self._enqueue(
                event="first_bot_speech_latency",
                duration_ms=round(latency_seconds * 1000, 2),
            )

        @self.turn_latency.event_handler("on_latency_breakdown")
        async def on_latency_breakdown(observer, breakdown):
            await self._enqueue(
                event="latency_breakdown",
                duration_ms=round(breakdown.total_secs * 1000, 2),
                details=breakdown.model_dump(mode="json"),
            )

    def observers(self) -> list:
        """Return observers to attach to PipelineTask."""
        return [self.service_metrics, self.turn_latency]

    async def _enqueue(
        self,
        *,
        event: str,
        duration_ms: float | None = None,
        details: dict | None = None,
    ) -> None:
        record = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "session_id": self._session_id,
            "event": event,
            "duration_ms": duration_ms,
            "source": "pipecat_builtin_metrics",
            "details": details or {},
        }
        if self._closed:
            return
        if self._writer_task is None:
            self._writer_task = asyncio.create_task(self._writer_loop())
        await self._queue.put(record)
        suffix = f" ({duration_ms}ms)" if duration_ms is not None else ""
        logger.info(f"LATENCY QUEUED {event}{suffix}")

    async def _writer_loop(self) -> None:
        while True:
            record = await self._queue.get()
            try:
                if record is None:
                    return
                with LATENCY_PATH.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(record) + "\n")
            finally:
                self._queue.task_done()

    async def shutdown(self) -> None:
        """Flush queued metrics without blocking live audio callbacks."""
        if self._writer_task is None or self._closed:
            return
        await self._queue.join()
        self._closed = True
        await self._queue.put(None)
        await self._writer_task


def new_session_id() -> str:
    return str(uuid4())
