"""Validation rules for untrusted LLM tool input."""

import re
from datetime import datetime, timezone


MAX_NAME_LENGTH = 100
MAX_QUESTION_LENGTH = 300
MAX_ANSWER_LENGTH = 1000
MAX_SCHEDULED_TIME_LENGTH = 100
MAX_EMAIL_LENGTH = 254
MAX_NOTES_LENGTH = 500

INTERVIEW_CONTEXT_WORDS = {
    "authorization", "availability", "background", "career", "compensation",
    "experience", "interview", "job", "location", "notice", "position",
    "role", "salary", "screening", "skill", "skills", "work",
}
EXPERIENCE_WORDS = {
    "background", "career", "experience", "project", "projects", "role",
    "skill", "skills", "worked", "work", "year", "years",
}
AVAILABILITY_WORDS = {
    "available", "availability", "day", "immediately", "month", "notice",
    "period", "week", "when",
}
AUTHORIZATION_LOCATION_WORDS = {
    "authorized", "authorization", "country", "location", "permit", "remote",
    "relocate", "relocation", "visa", "work",
}
COMPENSATION_WORDS = {
    "compensation", "dollar", "expected", "lakh", "pay", "range", "salary",
    "thousand",
}
DATE_TIME_WORDS = {
    "afternoon", "am", "date", "day", "evening", "friday", "monday",
    "morning", "next", "pm", "saturday", "sunday", "thursday", "time",
    "today", "tomorrow", "tuesday", "wednesday", "week",
}


def _clean(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())


def _is_english_text(value: str) -> bool:
    return bool(re.search(r"[A-Za-z]", value)) and all(
        ord(character) < 128 for character in value
    )


def _words(value: str) -> set[str]:
    return set(re.findall(r"[a-z]+", value.lower()))


def _validate_required_text(
    field_name: str,
    value: object,
    maximum: int,
    *,
    english_only: bool = True,
) -> tuple[str, str | None]:
    cleaned = _clean(value)
    if not cleaned:
        return "", f"{field_name} is required."
    if len(cleaned) > maximum:
        return "", f"{field_name} is too long. Keep it under {maximum} characters."
    if english_only and not _is_english_text(cleaned):
        return "", f"{field_name} must be provided in English."
    return cleaned, None


def validate_candidate_name(value: object) -> tuple[str, str | None]:
    return _validate_required_text(
        "Candidate name", value, MAX_NAME_LENGTH, english_only=False
    )


def _answer_is_related_to_question(question: str, answer: str) -> bool:
    question_words = _words(question)
    answer_words = _words(answer)
    if question_words & COMPENSATION_WORDS:
        return bool(re.search(r"\d|salary|compensation|pay|negotiable|range", answer.lower()))
    if question_words & AVAILABILITY_WORDS:
        return bool(answer_words & AVAILABILITY_WORDS or re.search(r"\d", answer))
    if question_words & AUTHORIZATION_LOCATION_WORDS:
        return bool(answer_words & AUTHORIZATION_LOCATION_WORDS or answer_words & {"yes", "no"})
    if question_words & EXPERIENCE_WORDS:
        return bool(answer_words & EXPERIENCE_WORDS or re.search(r"\d", answer))
    return bool(answer_words & INTERVIEW_CONTEXT_WORDS)


def validate_interview_question_and_answer(
    question: object, answer: object
) -> tuple[str, str, str | None]:
    raw_question = _clean(question)
    if raw_question and not _is_english_text(raw_question):
        return "", "", "Please ask the question in English only."
    clean_question, error = _validate_required_text(
        "Question", question, MAX_QUESTION_LENGTH
    )
    if error:
        return "", "", error
    if not _words(clean_question) & INTERVIEW_CONTEXT_WORDS:
        return "", "", "Question must be related to the HR interview."

    raw_answer = _clean(answer)
    if raw_answer and not _is_english_text(raw_answer):
        return "", "", "Please answer in English only."
    clean_answer, error = _validate_required_text(
        "Answer", answer, MAX_ANSWER_LENGTH
    )
    if error:
        return "", "", error
    if len(clean_answer.split()) > 150:
        return "", "", "Answer is too long. Keep it under 150 words."
    if not _answer_is_related_to_question(clean_question, clean_answer):
        return "", "", "Answer must be relevant to the interview question."
    return clean_question, clean_answer, None


def validate_scheduled_time(value: object) -> tuple[str, str | None]:
    scheduled_time, error = _validate_required_text(
        "Scheduled time", value, MAX_SCHEDULED_TIME_LENGTH
    )
    if error:
        return "", error
    try:
        parsed_time = datetime.fromisoformat(scheduled_time.replace("Z", "+00:00"))
    except ValueError:
        return "", (
            "Scheduled time must use ISO-8601 format, for example "
            "2026-12-20T10:30:00Z."
        )
    if parsed_time.tzinfo is None:
        return "", "Scheduled time must include a timezone, such as Z or +05:30."
    normalized_time = parsed_time.astimezone(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")
    return normalized_time, None


def validate_candidate_email(value: object) -> tuple[str, str | None]:
    email = _clean(value)
    if not email:
        return "", None
    if len(email) > MAX_EMAIL_LENGTH or not re.fullmatch(
        r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",
        email,
    ):
        return "", "Candidate email is invalid."
    return email, None


def validate_notes(value: object) -> tuple[str, str | None]:
    notes = _clean(value)
    if not notes:
        return "", None
    if len(notes) > MAX_NOTES_LENGTH:
        return "", f"Notes are too long. Keep them under {MAX_NOTES_LENGTH} characters."
    if not _is_english_text(notes):
        return "", "Notes must be provided in English."
    return notes, None
