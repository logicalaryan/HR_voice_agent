"""LLM function schemas exposed to the HR voice agent."""

from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema

from tools import save_candidate_answer_handler, schedule_interview_handler


save_candidate_answer_schema = FunctionSchema(
    name="save_candidate_answer",
    description="Save a candidate's answer to an HR screening question.",
    properties={
        "candidate_name": {"type": "string", "description": "The full name of the candidate."},
        "question": {"type": "string", "description": "The screening question that was asked."},
        "answer": {"type": "string", "description": "Summary of the candidate's spoken answer."},
    },
    required=["candidate_name", "question", "answer"],
    handler=save_candidate_answer_handler,
)

schedule_interview_schema = FunctionSchema(
    name="schedule_interview",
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
    handler=schedule_interview_handler,
)

HR_TOOLS = ToolsSchema(
    standard_tools=[save_candidate_answer_schema, schedule_interview_schema]
)
