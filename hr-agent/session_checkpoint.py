"""Shared resumable interview checkpoint creation and persistence."""

import json

import db


def _session_checkpoint(context, timings: dict[str, object]) -> str:
    """Build one bounded checkpoint for STT, TTS, and disconnects."""
    messages = list(context.messages)
    latest_messages = messages[-100:]
    older_messages = messages[:-100]
    summary = str(timings.get("conversation_summary", "")).strip()
    if not summary and older_messages:
        summary = "Earlier interview context:\n" + "\n".join(
            f"{message.get('role', 'unknown')}: "
            f"{str(message.get('content', ''))[:240]}"
            for message in older_messages[-10:]
            if isinstance(message, dict)
        )

    return json.dumps(
        {
            "version": 1,
            "summary": summary,
            "messages": latest_messages,
            "pending_tts_text": timings.get("pending_tts_text", ""),
        },
        default=str,
    )


def save_session_checkpoint(
    *,
    session_id: str,
    context,
    timings: dict[str, object],
    status: str,
    retry_count: int,
    last_successful_action: str,
    failure_reason: str,
) -> None:
    """Save the shared checkpoint through the database boundary."""
    db.save_interview_session(
        session_id=session_id,
        status=status,
        retry_count=retry_count,
        conversation_state=_session_checkpoint(context, timings),
        last_successful_action=last_successful_action,
        failure_reason=failure_reason,
    )
