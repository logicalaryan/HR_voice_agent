from loguru import logger
from pipecat.services.llm_service import FunctionCallParams

import db
from interview_flow import InterviewFlow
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


async def record_interview_answer_handler(params: FunctionCallParams) -> None:
    """Validate and record a candidate's interview answer in SQLite."""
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

    flow = None
    if isinstance(params.app_resources, dict):
        flow = params.app_resources.get("interview_flow")
    if isinstance(flow, InterviewFlow) and flow.is_duplicate_question(question):
        await _reject(
            params,
            "This question was already asked. Keep the answer, but ask the next "
            "screening question instead.",
        )
        return

    row_id = db.record_interview_answer(
        candidate_name=candidate_name,
        question=question,
        answer=answer,
    )
    if isinstance(flow, InterviewFlow):
        flow.record_question(question)
    logger.info(f"Saved candidate answer #{row_id} for {candidate_name}")
    await params.result_callback(
        {
            "status": "saved",
            "id": row_id,
            "candidate_name": candidate_name,
        }
    )


async def schedule_follow_up_interview_handler(params: FunctionCallParams) -> None:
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

    row_id = db.schedule_follow_up_interview(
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
