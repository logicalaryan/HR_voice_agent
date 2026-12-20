"""Block non-English transcripts before they reach the LLM."""

from pipecat.frames.frames import (
    OutputTransportMessageFrame,
    TTSSpeakFrame,
    TranscriptionFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor


ENGLISH_LANGUAGE_CODES = {"en", "en-us", "en-gb", "en-in", "en-au", "en-ca"}
ENGLISH_ONLY_MESSAGE = "Please ask or answer in English only."


def _is_english_transcript(frame: TranscriptionFrame) -> bool:
    language = str(frame.language or "").lower()
    if language and language not in ENGLISH_LANGUAGE_CODES:
        return False
    return all(ord(character) < 128 for character in frame.text)


class EnglishTranscriptGuard(FrameProcessor):
    """Prevent non-English final transcript text from reaching Gemini."""

    async def process_frame(self, frame, direction: FrameDirection):
        if (
            direction == FrameDirection.DOWNSTREAM
            and isinstance(frame, TranscriptionFrame)
            and frame.text.strip()
            and not _is_english_transcript(frame)
        ):
            await self.push_frame(
                OutputTransportMessageFrame(
                    message={
                        "label": "rtvi-ai",
                        "type": "error",
                        "data": {
                            "error": ENGLISH_ONLY_MESSAGE,
                            "message": ENGLISH_ONLY_MESSAGE,
                            "source": "language_guard",
                            "retryable": True,
                            "fatal": False,
                        },
                    }
                ),
                direction,
            )
            await self.push_frame(TTSSpeakFrame(text=ENGLISH_ONLY_MESSAGE), direction)
            return

        await self.push_frame(frame, direction)
