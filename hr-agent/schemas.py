"""LLM function schemas exposed to the HR voice agent."""

from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema

from tools import (
    record_interview_answer_handler,
    schedule_follow_up_interview_handler,
)


record_interview_answer_schema = FunctionSchema(
    name="record_interview_answer",
    description="Record a candidate's answer to an HR interview question.",
    properties={
        "candidate_name": {"type": "string", "description": "The full name of the candidate."},
        "question": {"type": "string", "description": "The screening question that was asked."},
        "answer": {"type": "string", "description": "Summary of the candidate's spoken answer."},
    },
    required=["candidate_name", "question", "answer"],
    handler=record_interview_answer_handler,
)

schedule_follow_up_interview_schema = FunctionSchema(
    name="schedule_follow_up_interview",
    description="Schedule a follow-up interview with the hiring team.",
    properties={
        "candidate_name": {"type": "string", "description": "The full name of the candidate."},
        "scheduled_time": {
            "type": "string",
            "description": (
                "The agreed interview time in ISO-8601 format with a timezone, "
                "for example 2026-12-20T10:30:00Z."
            ),
        },
        "candidate_email": {"type": "string", "description": "The candidate's email address if provided."},
        "notes": {"type": "string", "description": "Optional notes about the role or screening outcome."},
    },
    required=["candidate_name", "scheduled_time"],
    handler=schedule_follow_up_interview_handler,
)

HR_TOOLS = ToolsSchema(
    standard_tools=[record_interview_answer_schema, schedule_follow_up_interview_schema]
)
