## Step 1: Scaffold HR AI Voice Agent (`hr-agent/`)

1. **Before**: Only documentation and planning folders (`agents/`, `architecture/`, `user/`, `steps/`, `errors/`, `explaination/`) existed; no application code or dependencies were present.
2. **After**: Created `hr-agent/` with `bot.py` (`build_pipeline(transport)` + `SmallWebRTCTransport` + Silero VAD + Groq STT/LLM/TTS), `prompts.py`, `tools.py` (`save_candidate_answer`, `schedule_interview`), `db.py` (SQLite), `.env`, `.env.example`, `requirements.txt`, and `hr-agent/frontend/` (Vite + React + `@pipecat-ai/client-js` + `@pipecat-ai/small-webrtc-transport`). Installed Python dependencies into `hr-agent/.venv` and frontend npm dependencies into `hr-agent/frontend/node_modules`, and built the frontend.
3. **Why changed**: Implemented the architecture defined in `architecture/architect.md`, `architecture/tech.md`, and `architecture/design.md`, using `GroqTTSService` instead of `KokoroTTSService` because `pipecat-ai[kokoro]` depends on `numba`, which does not support Python 3.14.
4. **How this can break**: If `GROQ_API_KEY` is missing in `hr-agent/.env` or Groq free-tier rate limits are exceeded, STT/LLM/TTS calls will fail at runtime when a WebRTC client connects.

## Step 2: Fix Pipecat 1.18 Pipeline Startup, Tool Signatures, TTS Voice, and RTVI 2.4 Frontend Transcripts

1. **Before**: `bot.py` crashed after WebRTC offer (`AttributeError: 'GroqLLMService' object has no attribute 'create_context_aggregator'`), leaving the browser showing Connected with no active bot (`Client not connected. Queuing app-message`); `tools.py` used positional args instead of `params.arguments`; `.env` used retired `Fritz-PlayAI` voice; `App.jsx` listened to deprecated `onUserTranscript`/`onBotTranscript` events.
2. **After**: Updated `bot.py` to load `hr-agent/.env` by absolute path, use `LLMContextAggregatorPair` with `LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer())`, queue `LLMRunFrame()` on connect, and use `GroqLLMService.Settings` / `GroqTTSService.Settings(voice="autumn")`; updated `tools.py` handlers to read `params.arguments`; updated `.env` and `.env.example` to `GROQ_TTS_VOICE=autumn`; updated `App.jsx` to handle `onUserInput`, `onBotOutput`, explicit `audio.play()`, and RTVI server error payloads.
3. **Why changed**: Align backend and React client with Pipecat 1.18.0 and RTVI 2.4 APIs so the pipeline starts cleanly on connect and streams both audio and live transcripts back to the browser.
4. **How this can break**: If `GROQ_API_KEY` in `hr-agent/.env` remains invalid (`401 Invalid API Key`) or the Groq account has not accepted the `canopylabs/orpheus-v1-english` model terms in Groq Console, Groq API calls will fail and surface an error banner in the UI.

## Step 3: Fix Local Voice Cracking and Audio Interruptions

1. **Before**: `bot.py` enabled WebRTC audio but did not explicitly set the input and output sample rates. Deepgram STT, Deepgram TTS, Pipecat, and the WebRTC transport could therefore rely on separate defaults while passing audio frames through the same pipeline. This could cause cracking, gaps, or audio breaking during local testing.
2. **After**: Set the microphone/STT input rate to `16000` Hz and the assistant/TTS output rate to `24000` Hz. Applied the same values to `DeepgramSTTService`, `DeepgramTTSService`, `TransportParams`, and `PipelineParams` through the transport setup so every audio stage uses the same expected format.
3. **Why changed**: Explicit, consistent sample-rate settings prevent audio frames from being interpreted at the wrong speed or with inconsistent timing between the browser, WebRTC transport, Pipecat, and Deepgram services.
4. **How this can break**: If a future transport or provider requires a different sample rate, hardcoded values may cause resampling or incompatibility. The rates must be changed together across the pipeline and transport.

## Step 4: Report Browser Audio and Connection Failures Clearly

1. **Before**: `App.jsx` ignored errors from `audio.play()` with an empty catch handler, so the browser could block assistant audio without telling the user. The `onError` callback displayed an error but left the status as `connected`.
2. **After**: The audio playback catch handler now logs the error and shows a user-facing message. The `onError` callback now changes the UI status to `disconnected` as well as displaying the error message.
3. **Why changed**: A failed audio element or backend/client error should be visible to the user. The status must not claim that the bot is connected when the client has reported an error.
4. **How this can break**: Some browser autoplay restrictions may still block playback even after a successful WebRTC connection. The user may need to click Connect again or grant microphone/audio permission.
