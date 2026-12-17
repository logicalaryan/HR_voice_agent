from loguru import logger
from pipecat.services.llm_service import FunctionCallParams

import db
from validate import (
    validate_candidate_email,
    validate_candidate_name,
    validate_interview_question_and_answer,
    validate_notes,
    validate_scheduled_time,
)


async def _reject(params: FunctionCallParams, reason: str) -> None:
    """Return a safe rejection without writing invalid data to the database."""
    logger.warning(f"Rejected untrusted LLM tool input: {reason}")
    await params.result_callback({"status": "rejected", "reason": reason})


async def save_candidate_answer_handler(params: FunctionCallParams) -> None:
    """Validate and save a candidate's screening answer to SQLite."""
    arguments = params.arguments
    if not isinstance(arguments, dict):
        await _reject(params, "Tool arguments must be a JSON object.")
        return

    candidate_name, error = validate_candidate_name(arguments.get("candidate_name"))
    if error:
        await _reject(params, error)
        return

    question, answer, error = validate_interview_question_and_answer(
        arguments.get("question"), arguments.get("answer")
    )
    if error:
        await _reject(params, error)
        return

    row_id = db.save_candidate_answer(
        candidate_name=candidate_name,
        question=question,
        answer=answer,
    )
    logger.info(f"Saved candidate answer #{row_id} for {candidate_name}")
    await params.result_callback(
        {
            "status": "saved",
            "id": row_id,
            "candidate_name": candidate_name,
        }
    )


async def schedule_interview_handler(params: FunctionCallParams) -> None:
    """Validate and schedule a follow-up interview in SQLite."""
    arguments = params.arguments
    if not isinstance(arguments, dict):
        await _reject(params, "Tool arguments must be a JSON object.")
        return

    candidate_name, error = validate_candidate_name(arguments.get("candidate_name"))
    if error:
        await _reject(params, error)
        return

    scheduled_time, error = validate_scheduled_time(arguments.get("scheduled_time"))
    if error:
        await _reject(params, error)
        return

    candidate_email, error = validate_candidate_email(
        arguments.get("candidate_email", "")
    )
    if error:
        await _reject(params, error)
        return

    notes, error = validate_notes(arguments.get("notes", ""))
    if error:
        await _reject(params, error)
        return

    row_id = db.schedule_interview(
        candidate_name=candidate_name,
        scheduled_time=scheduled_time,
        candidate_email=candidate_email,
        notes=notes,
    )
    logger.info(f"Scheduled interview #{row_id} for {candidate_name} at {scheduled_time}")
    await params.result_callback(
        {
            "status": "scheduled",
            "id": row_id,
            "candidate_name": candidate_name,
            "scheduled_time": scheduled_time,
        }
    )
