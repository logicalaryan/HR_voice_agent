"""Failure and recovery behavior for the real-time voice session."""

import asyncio
import re

from loguru import logger
from pipecat.frames.frames import (
    EndFrame,
    OutputTransportMessageFrame,
    TTSAudioRawFrame,
    TTSSpeakFrame,
    TTSTextFrame,
    TranscriptionFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed
from pipecat.processors.frame_processor import FrameDirection

from session_checkpoint import save_session_checkpoint


def _status_code(error) -> int | None:
    """Extract a useful HTTP or WebSocket code from a provider error."""
    for attribute in ("status_code", "code", "status"):
        value = getattr(error, attribute, None)
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)

    match = re.search(r"\b(\d{3,4})\b", str(error))
    return int(match.group(1)) if match else None


class STTRecoveryObserver(BaseObserver):
    """Reset consecutive STT failures after a valid transcript arrives."""

    def __init__(self, timings: dict[str, object]):
        super().__init__(observe_every_push=False)
        self._timings = timings

    async def on_push_frame(self, data: FramePushed):
        if (
            data.direction == FrameDirection.DOWNSTREAM
            and isinstance(data.frame, TranscriptionFrame)
            and data.frame.text.strip()
        ):
            self._timings["stt_failure_count"] = 0
            self._timings["stt_reconnect_attempts"] = 0


class TTSRecoveryObserver(BaseObserver):
    """Reset consecutive TTS failures after real audio is produced."""

    def __init__(self, timings: dict[str, object]):
        super().__init__(observe_every_push=False)
        self._timings = timings

    async def on_push_frame(self, data: FramePushed):
        if (
            data.direction == FrameDirection.DOWNSTREAM
            and isinstance(data.frame, TTSTextFrame)
            and data.frame.text.strip()
        ):
            self._timings["pending_tts_text"] = data.frame.text.strip()
        if (
            data.direction == FrameDirection.DOWNSTREAM
            and isinstance(data.frame, TTSAudioRawFrame)
            and data.frame.audio
        ):
            self._timings["tts_failure_count"] = 0
            self._timings["pending_tts_text"] = ""


class STTFailureHandler:
    """Handle consecutive STT failures without hiding them from the candidate."""

    def __init__(
        self,
        *,
        task,
        context,
        session_id: str,
        timings: dict[str, object],
        max_failures: int = 3,
    ):
        self._task = task
        self._context = context
        self._session_id = session_id
        self._timings = timings
        self._max_failures = max_failures

    async def _reconnect_stt(self, stt_service, attempt: int) -> None:
        """Request the service's reconnect path after a bounded backoff."""
        delay_seconds = 2 ** (attempt - 1)
        logger.warning(
            f"Waiting {delay_seconds}s before STT reconnect attempt {attempt}/2"
        )
        await asyncio.sleep(delay_seconds)

        if self._timings.get("client_disconnected"):
            return

        reconnect = getattr(stt_service, "_request_reconnect", None)
        if callable(reconnect):
            await reconnect()
        else:
            logger.error("STT service does not expose a reconnect method")

    def _frontend_error_frame(
        self, message: str, *, retryable: bool, code: int | None = None
    ):
        """Send a safe, structured STT error to the browser UI."""
        failure_count = int(self._timings.get("stt_failure_count", 0))
        return OutputTransportMessageFrame(
            message={
                "label": "rtvi-ai",
                "type": "error",
                "id": f"stt-failure-{failure_count}",
                "data": {
                    "error": message,
                    "message": message,
                    "source": "stt",
                    "code": code,
                    "failure_count": failure_count,
                    "retryable": retryable,
                    "fatal": not retryable,
                },
            }
        )

    async def handle(self, stt_service, error) -> None:
        failure_count = int(self._timings.get("stt_failure_count", 0)) + 1
        self._timings["stt_failure_count"] = failure_count
        code = _status_code(error)
        logger.error(
            f"SERVICE_STATUS service=DeepgramSTT status=failed code={code or 'unknown'} "
            f"failure={failure_count}/{self._max_failures} message={error}"
        )

        if failure_count < self._max_failures:
            reconnect_attempt = int(
                self._timings.get("stt_reconnect_attempts", 0)
            ) + 1
            self._timings["stt_reconnect_attempts"] = reconnect_attempt
            await self._reconnect_stt(stt_service, reconnect_attempt)
            if self._timings.get("client_disconnected"):
                return
            await self._task.queue_frames(
                [
                    self._frontend_error_frame(
                        "I'm having trouble understanding you. Please repeat.",
                        retryable=True,
                        code=code,
                    ),
                    TTSSpeakFrame(
                        text="I'm having trouble understanding you. Please repeat."
                    )
                ]
            )
            return

        save_session_checkpoint(
            session_id=self._session_id,
            context=self._context,
            timings=self._timings,
            status="paused",
            retry_count=failure_count,
            last_successful_action="last completed conversation turn",
            failure_reason=f"STT unavailable after {failure_count} failures: {error}",
        )
        await self._task.queue_frames(
            [
                self._frontend_error_frame(
                    "The voice service is unavailable. Your progress was saved, and the conversation is ending.",
                    retryable=False,
                    code=code,
                ),
                TTSSpeakFrame(
                    text=(
                        "I'm having a technical issue. I saved your progress, "
                        "so this conversation is ending now."
                    )
                ),
                EndFrame(),
            ]
        )


class TTSFailureHandler:
    """Report TTS failures and end a silent session after repeated failures."""

    def __init__(
        self,
        *,
        task,
        context,
        session_id: str,
        timings: dict[str, object],
        max_failures: int = 3,
    ):
        self._task = task
        self._context = context
        self._session_id = session_id
        self._timings = timings
        self._max_failures = max_failures

    async def handle(self, tts_service, error) -> None:
        if self._timings.get("client_disconnected"):
            return
        failure_count = int(self._timings.get("tts_failure_count", 0)) + 1
        self._timings["tts_failure_count"] = failure_count
        code = _status_code(error)
        retryable = failure_count < self._max_failures
        message = (
            "The agent audio service is reconnecting. Please wait a moment."
            if retryable
            else "The agent audio service is unavailable. Please reconnect and try again."
        )
        logger.error(
            f"SERVICE_STATUS service=DeepgramTTS status=failed code={code or 'unknown'} "
            f"failure={failure_count}/{self._max_failures} message={error}"
        )

        if retryable:
            reconnect = getattr(tts_service, "_try_reconnect", None)
            if callable(reconnect):
                reconnected = await reconnect(max_retries=1)
                if self._timings.get("client_disconnected"):
                    return
                if reconnected and self._timings.get("pending_tts_text"):
                    await self._task.queue_frames(
                        [TTSSpeakFrame(text=str(self._timings["pending_tts_text"]))]
                    )
        else:
            save_session_checkpoint(
                session_id=self._session_id,
                context=self._context,
                timings=self._timings,
                status="paused",
                retry_count=failure_count,
                last_successful_action="last completed conversation turn",
                failure_reason=f"TTS unavailable after {failure_count} failures: {error}",
            )
        await self._task.queue_frames(
            [
                OutputTransportMessageFrame(
                    message={
                        "label": "rtvi-ai",
                        "type": "error",
                        "id": f"tts-failure-{failure_count}",
                        "data": {
                            "error": message,
                            "message": message,
                            "source": "tts",
                            "code": code,
                            "failure_count": failure_count,
                            "retryable": retryable,
                            "fatal": not retryable,
                        },
                    }
                ),
                *([EndFrame()] if not retryable else []),
            ]
        )
