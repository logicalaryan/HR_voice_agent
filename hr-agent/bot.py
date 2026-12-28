import asyncio
import os
import json
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import LLMRunFrame, OutputTransportMessageFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.runner.types import RunnerArguments, SmallWebRTCRunnerArguments
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.deepgram.tts import DeepgramTTSService
from pipecat.services.google.llm import GoogleLLMService
from pipecat.services.tts_service import TextAggregationMode
from pipecat.transports.base_transport import BaseTransport, TransportParams
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport

import db
from failure_handler import (
    STTFailureHandler,
    STTRecoveryObserver,
    TTSFailureHandler,
    TTSRecoveryObserver,
)
from interview_flow import InterviewFlow
from language_guard import EnglishTranscriptGuard
from latency import PipecatMetricsLogger, new_session_id
from prompts import HR_SYSTEM_PROMPT
import resume_api  # noqa: F401 - registers the resume route with Pipecat's FastAPI app
from schemas import HR_TOOLS
from session_checkpoint import save_session_checkpoint
from transcript_guard import DuplicateTranscriptGuard

ENV_PATH = Path(__file__).resolve().parent / ".env"
DISCONNECT_GRACE_SECONDS = 5 * 60
load_dotenv(ENV_PATH, override=True)


async def build_pipeline(
    transport: BaseTransport,
    restored_messages: list[dict] | None = None,
) -> tuple[PipelineTask, BaseTransport]:
    """Build the shared HR voice pipeline for web or phone transports."""
    load_dotenv(ENV_PATH, override=True)
    db.init_db()

    deepgram_api_key = (os.getenv("DEEPGRAM_API_KEY") or "").strip()
    if not deepgram_api_key:
        raise RuntimeError(f"DEEPGRAM_API_KEY is missing. Set it in {ENV_PATH}.")

    gemini_api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not gemini_api_key:
        raise RuntimeError(f"GEMINI_API_KEY is missing. Set it in {ENV_PATH}.")

    stt = DeepgramSTTService(
        api_key=deepgram_api_key,
        sample_rate=16000,
        settings=DeepgramSTTService.Settings(
            model="nova-3-general",
            language="en-US",
        ),
    )
    llm = GoogleLLMService(
        api_key=gemini_api_key,
        settings=GoogleLLMService.Settings(
            model=(os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip(),
        ),
    )
    tts = DeepgramTTSService(
        api_key=deepgram_api_key,
        sample_rate=24000,
        text_aggregation_mode=TextAggregationMode.SENTENCE,
        settings=DeepgramTTSService.Settings(
            voice=(os.getenv("DEEPGRAM_TTS_VOICE") or "aura-2-thalia-en").strip(),
        ),
    )

    messages = [{"role": "system", "content": HR_SYSTEM_PROMPT}]
    if restored_messages:
        messages = restored_messages
        messages.append(
            {
                "role": "system",
                "content": (
                    "This is a resumed interview. Continue naturally from the saved "
                    "conversation and ask only the next unanswered question."
                ),
            }
        )
    context = LLMContext(
        messages=messages,
        tools=HR_TOOLS,
    )
    context_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=SileroVADAnalyzer(
                params=VADParams(stop_secs=0.5),
            ),
        ),
    )
    timings: dict[str, object] = {
        "turn_id": 0,
        "stt_failure_count": 0,
        "stt_reconnect_attempts": 0,
        "tts_failure_count": 0,
        "pending_tts_text": "",
        "client_disconnected": False,
    }
    session_id = new_session_id()
    metrics_logger = PipecatMetricsLogger(session_id)
    heartbeat_task: asyncio.Task | None = None
    stt_recovery_observer = STTRecoveryObserver(timings)
    tts_recovery_observer = TTSRecoveryObserver(timings)
    interview_flow = InterviewFlow()

    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            DuplicateTranscriptGuard(),
            EnglishTranscriptGuard(),
            context_aggregator.user(),
            llm,
            tts,
            transport.output(),
            context_aggregator.assistant(),
        ]
    )

    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            enable_metrics=True,
            enable_usage_metrics=True,
            audio_in_sample_rate=16000,
            audio_out_sample_rate=24000,
        ),
        observers=[
            *metrics_logger.observers(),
            stt_recovery_observer,
            tts_recovery_observer,
        ],
        app_resources={"interview_flow": interview_flow},
    )
    stt_failure_handler = STTFailureHandler(
        task=task,
        context=context,
        session_id=session_id,
        timings=timings,
        max_failures=3,
    )
    tts_failure_handler = TTSFailureHandler(
        task=task,
        context=context,
        session_id=session_id,
        timings=timings,
        max_failures=3,
    )

    async def expire_disconnected_session() -> None:
        await asyncio.sleep(DISCONNECT_GRACE_SECONDS)
        saved_session = db.load_interview_session(session_id)
        if saved_session and saved_session["status"] == "waiting_for_candidate":
            db.update_interview_session_status(
                session_id,
                "ended",
                "Candidate did not return before the disconnect grace period expired.",
            )
            logger.info(f"Session expired after disconnect grace period: {session_id}")

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        nonlocal heartbeat_task
        logger.info(f"Client connected: {client}")
        if heartbeat_task and not heartbeat_task.done():
            heartbeat_task.cancel()

        async def send_heartbeat() -> None:
            try:
                while not timings.get("client_disconnected"):
                    await asyncio.sleep(5)
                    if timings.get("client_disconnected"):
                        return
                    await task.queue_frames(
                        [
                            OutputTransportMessageFrame(
                                message={
                                    "label": "rtvi-ai",
                                    "type": "server-message",
                                    "data": {"event": "heartbeat"},
                                }
                            )
                        ]
                    )
            except asyncio.CancelledError:
                return

        await task.queue_frames(
            [
                OutputTransportMessageFrame(
                    message={
                        "label": "rtvi-ai",
                        "type": "server-message",
                        "data": {
                            "event": "session_id",
                            "session_id": session_id,
                        },
                    }
                ),
                OutputTransportMessageFrame(
                    message={
                        "label": "rtvi-ai",
                        "type": "server-message",
                        "data": {
                            "event": "service_health",
                            "services": {
                                "backend": "ready",
                                "stt": "ready",
                                "gemini": "ready",
                                "tts": "ready",
                            },
                        },
                    }
                ),
                LLMRunFrame(),
            ]
        )
        heartbeat_task = asyncio.create_task(send_heartbeat())

    @stt.event_handler("on_connection_error")
    async def on_stt_connection_error(stt_service, error):
        await stt_failure_handler.handle(stt_service, error)

    @tts.event_handler("on_connection_error")
    async def on_tts_connection_error(tts_service, error):
        await tts_failure_handler.handle(tts_service, error)

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        nonlocal heartbeat_task
        logger.info(f"Client disconnected: {client}")
        timings["client_disconnected"] = True
        if heartbeat_task and not heartbeat_task.done():
            heartbeat_task.cancel()
            heartbeat_task = None
        save_session_checkpoint(
            session_id=session_id,
            context=context,
            timings=timings,
            status="waiting_for_candidate",
            retry_count=max(
                int(timings.get("stt_failure_count", 0)),
                int(timings.get("tts_failure_count", 0)),
            ),
            last_successful_action="last completed conversation turn",
            failure_reason="Candidate disconnected; waiting for resume.",
        )
        asyncio.create_task(expire_disconnected_session())
        await metrics_logger.shutdown()
        await task.cancel()

    @task.event_handler("on_pipeline_error")
    async def on_pipeline_error(task, frame):
        logger.error(f"Pipeline error: {frame}")
        await task.queue_frames(
            [
                OutputTransportMessageFrame(
                    message={
                        "label": "rtvi-ai",
                        "type": "error",
                        "data": {
                            "error": "The voice pipeline reported an internal error.",
                            "message": "The voice pipeline reported an internal error.",
                            "source": "pipeline",
                            "retryable": True,
                            "fatal": False,
                        },
                    }
                )
            ]
        )

    return task, transport


async def bot(runner_args: RunnerArguments) -> None:
    """Pipecat runner entry point."""
    if isinstance(runner_args, SmallWebRTCRunnerArguments):
        transport = SmallWebRTCTransport(
            webrtc_connection=runner_args.webrtc_connection,
            params=TransportParams(
                audio_in_enabled=True,
                audio_out_enabled=True,
                audio_in_sample_rate=16000,
                audio_out_sample_rate=24000,
            ),
        )
    else:
        raise RuntimeError(
            f"Unsupported runner_args type: {type(runner_args)}. "
            "Use -t webrtc for SmallWebRTCTransport."
        )

    restored_messages = None
    if isinstance(runner_args.body, dict):
        resume_session_id = str(runner_args.body.get("resume_session_id", "")).strip()
        if resume_session_id:
            saved_session = db.load_interview_session(resume_session_id)
            if saved_session is None:
                logger.warning(f"Resume session not found: {resume_session_id}")
            else:
                db.update_interview_session_status(
                    resume_session_id, "resumed", "Candidate resumed the interview."
                )
                try:
                    saved_state = json.loads(saved_session["conversation_state"])
                    saved_summary = ""
                    if isinstance(saved_state, dict):
                        saved_summary = str(saved_state.get("summary", "")).strip()
                        raw_messages = saved_state.get("messages", [])
                    else:
                        raw_messages = saved_state
                    if isinstance(raw_messages, list) and all(
                        isinstance(message, dict)
                        and message.get("role") in {"system", "user", "assistant"}
                        and isinstance(message.get("content"), str)
                        for message in raw_messages
                    ):
                        restored_messages = raw_messages
                        if saved_summary:
                            restored_messages.insert(
                                0,
                                {
                                    "role": "system",
                                    "content": f"Saved interview summary:\n{saved_summary}",
                                },
                            )
                    else:
                        logger.warning("Saved resume state has an invalid message format")
                except (TypeError, json.JSONDecodeError):
                    logger.warning("Saved resume state is not valid JSON")

    task, _ = await build_pipeline(transport, restored_messages=restored_messages)
    runner = PipelineRunner(handle_sigint=runner_args.handle_sigint)
    await runner.run(task)


if __name__ == "__main__":
    from pipecat.runner.run import main

    main()
