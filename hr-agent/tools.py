from loguru import logger
from pipecat.services.llm_service import FunctionCallParams

import db


async def save_candidate_answer_handler(params: FunctionCallParams) -> None:
    """Save a candidate's screening answer to SQLite."""
    candidate_name = str(params.arguments.get("candidate_name", "Unknown"))
    question = str(params.arguments.get("question", ""))
    answer = str(params.arguments.get("answer", ""))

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
    """Schedule a follow-up interview in SQLite."""
    candidate_name = str(params.arguments.get("candidate_name", "Unknown"))
    scheduled_time = str(params.arguments.get("scheduled_time", ""))
    candidate_email = str(params.arguments.get("candidate_email", ""))
    notes = str(params.arguments.get("notes", ""))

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
