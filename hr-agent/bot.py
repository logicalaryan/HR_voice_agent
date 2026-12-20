import os
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import LLMRunFrame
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
from pipecat.transports.base_transport import BaseTransport, TransportParams
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport

import db
from failure_handler import STTFailureHandler, STTRecoveryObserver
from interview_flow import InterviewFlow
from language_guard import EnglishTranscriptGuard
from latency import PipecatMetricsLogger, new_session_id
from prompts import HR_SYSTEM_PROMPT
from schemas import HR_TOOLS

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH, override=True)


async def build_pipeline(transport: BaseTransport) -> tuple[PipelineTask, BaseTransport]:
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
            detect_language=False,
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
        settings=DeepgramTTSService.Settings(
            voice=(os.getenv("DEEPGRAM_TTS_VOICE") or "aura-2-thalia-en").strip(),
        ),
    )

    context = LLMContext(
        messages=[{"role": "system", "content": HR_SYSTEM_PROMPT}],
        tools=HR_TOOLS,
    )
    context_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=SileroVADAnalyzer(),
        ),
    )
    timings: dict[str, object] = {
        "turn_id": 0,
        "stt_failure_count": 0,
        "stt_reconnect_attempts": 0,
    }
    session_id = new_session_id()
    metrics_logger = PipecatMetricsLogger(session_id)
    stt_recovery_observer = STTRecoveryObserver(timings)
    interview_flow = InterviewFlow()

    pipeline = Pipeline(
        [
            transport.input(),
            stt,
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
        observers=[*metrics_logger.observers(), stt_recovery_observer],
        app_resources={"interview_flow": interview_flow},
    )
    stt_failure_handler = STTFailureHandler(
        task=task,
        context=context,
        session_id=session_id,
        timings=timings,
        max_failures=3,
    )

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        logger.info(f"Client connected: {client}")
        await task.queue_frames([LLMRunFrame()])

    @stt.event_handler("on_connection_error")
    async def on_stt_connection_error(stt_service, error):
        await stt_failure_handler.handle(stt_service, error)

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        logger.info(f"Client disconnected: {client}")
        await metrics_logger.shutdown()
        await task.cancel()

    @task.event_handler("on_pipeline_error")
    async def on_pipeline_error(task, frame):
        logger.error(f"Pipeline error: {frame}")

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

    task, _ = await build_pipeline(transport)
    runner = PipelineRunner(handle_sigint=runner_args.handle_sigint)
    await runner.run(task)


if __name__ == "__main__":
    from pipecat.runner.run import main

    main()
