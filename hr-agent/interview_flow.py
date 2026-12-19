"""Session-level interview flow state and duplicate-question protection."""

import re
from difflib import SequenceMatcher


SCREENING_TOPICS = (
    "relevant background and experience",
    "availability or notice period",
    "work authorization or location preference",
    "expected compensation range",
)


class InterviewFlow:
    """Track one candidate's screening questions for one voice session."""

    def __init__(self) -> None:
        self._asked_questions: list[str] = []

    @staticmethod
    def _normalize(question: str) -> str:
        return " ".join(re.findall(r"[a-z0-9]+", question.lower()))

    def is_duplicate_question(self, question: str) -> bool:
        """Return true when a new question is effectively the same as an old one."""
        normalized = self._normalize(question)
        if not normalized:
            return False

        new_words = set(normalized.split())
        for previous in self._asked_questions:
            previous_words = set(previous.split())
            similarity = SequenceMatcher(None, normalized, previous).ratio()
            shared_words = len(new_words & previous_words) / max(
                len(new_words | previous_words), 1
            )
            if similarity >= 0.82 or shared_words >= 0.75:
                return True
        return False

    def record_question(self, question: str) -> None:
        normalized = self._normalize(question)
        if normalized and normalized not in self._asked_questions:
            self._asked_questions.append(normalized)

    @property
    def questions_asked(self) -> tuple[str, ...]:
        return tuple(self._asked_questions)

    def prompt_rules(self) -> str:
        """Return concise rules that keep Gemini moving through the flow."""
        topics = "; ".join(SCREENING_TOPICS)
        return (
            "Interview flow control: ask only one question at a time. Cover these "
            f"topics in order when possible: {topics}. Never ask a question that "
            "has already been asked. If a save tool call is rejected as a duplicate, "
            "acknowledge the answer briefly and move to the next topic."
        )
