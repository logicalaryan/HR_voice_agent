"""Failure and recovery behavior for the real-time voice session."""

import json

from loguru import logger
from pipecat.frames.frames import EndFrame, TTSSpeakFrame

import db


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

    def _conversation_snapshot(self) -> str:
        """Keep a bounded, text-only snapshot for future resume support."""
        return json.dumps(self._context.messages[-20:], default=str)

    async def handle(self, stt_service, error) -> None:
        failure_count = int(self._timings.get("stt_failure_count", 0)) + 1
        self._timings["stt_failure_count"] = failure_count
        logger.error(
            f"STT failure {failure_count}/{self._max_failures}: {error}"
        )

        if failure_count < self._max_failures:
            await self._task.queue_frames(
                [
                    TTSSpeakFrame(
                        text="I'm having trouble understanding you. Please repeat."
                    )
                ]
            )
            return

        db.save_interview_session(
            session_id=self._session_id,
            status="paused",
            retry_count=failure_count,
            conversation_state=self._conversation_snapshot(),
            last_successful_action="last completed conversation turn",
            failure_reason=(
                f"STT unavailable after {failure_count} failures: {error}"
            ),
        )
        await self._task.queue_frames(
            [
                TTSSpeakFrame(
                    text=(
                        "I'm having a technical issue. I saved your progress, "
                        "so this conversation is ending now."
                    )
                ),
                EndFrame(),
            ]
        )
