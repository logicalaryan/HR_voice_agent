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

## Step 5: Fix Database Environment-Variable Loading Order

1. **Before**: `db.py` selected `DB_PATH` as soon as it was imported. In `bot.py`, the `db` module was imported before `.env` was loaded, so a custom `DB_PATH` setting could be ignored.
2. **After**: `db.py` now loads the project `.env` file before reading `DB_PATH`. Relative database paths are resolved from the `hr-agent` folder, while absolute paths are kept unchanged.
3. **Why changed**: The database must use the location configured by the user instead of silently falling back to `hr_agent.db` or using a path based on the current terminal folder.
4. **How this can break**: If `DB_PATH` points to a folder that does not exist or is not writable, SQLite will still fail to open the database.

## Step 6: Separate LLM Schemas from Tool Handlers

1. **Before**: `tools.py` contained both the Python functions that perform database actions and the Pipecat `FunctionSchema`/`ToolsSchema` definitions that describe those actions to the LLM.
2. **After**: Created `hr-agent/schemas.py` for the LLM function schemas and the `HR_TOOLS` collection. `tools.py` now contains only the function-call handlers and their database behavior. `bot.py` imports `HR_TOOLS` from `schemas.py`.
3. **Why changed**: This separates responsibilities. Tool handlers contain application behavior, while schemas contain the public contract given to the LLM. New tools can be added with less risk of making `tools.py` difficult to understand.
4. **How this can break**: A schema must still point to the correct handler. If a handler is renamed or its arguments change without updating `schemas.py`, the LLM tool call can fail.

## Step 7: Validate Untrusted Gemini Tool Input

1. **Before**: `tools.py` converted Gemini arguments directly to strings and saved them. Empty names, questions, and answers were accepted. Long or off-topic answers, invalid emails, unclear interview times, and non-English prose could reach SQLite.
2. **After**: Added validation helpers in `tools.py`. Candidate names, questions, and answers are required and length-limited. Questions and answers are checked for English text and interview relevance. Interview scheduling now validates the candidate name, date/time text, optional email, and notes. Invalid tool calls return a rejected result and are not saved.
3. **Why changed**: LLM output is untrusted input. Validation belongs in the backend before database writes, even when the LLM schema describes the expected types.
4. **How this can break**: Simple keyword checks can reject a valid but unusually worded answer or accept a cleverly worded off-topic answer. A stronger future design would use structured date parsing, email validation libraries, and human review for sensitive HR decisions.

## Step 8: Move Validation Rules into `validate.py`

1. **Before**: `tools.py` contained tool handlers and all validation constants, keyword rules, text checks, email checks, scheduling checks, and answer-relevance checks.
2. **After**: Created `hr-agent/validate.py` for validation rules. `tools.py` now only receives tool calls, calls the validators, writes accepted values through `db.py`, returns rejection results, and logs outcomes.
3. **Why changed**: This keeps tool orchestration separate from validation policy. Validation rules can now be reviewed, tested, and changed without making the tool handlers difficult to read.
4. **How this can break**: If a validator is removed or renamed without updating the imports in `tools.py`, the backend will fail when importing the tool module. Keyword-based relevance checks may also reject unusual but valid answers.

## Step 8: Store Latency Measurements in a Separate JSONL File

1. **Before**: Timing measurements were intended to appear only in the backend terminal and were mixed with pipeline code in `bot.py`.
2. **After**: Created `hr-agent/latency.py`. It records user-stop, final STT, first LLM response, and first TTS audio events in `hr-agent/latency.jsonl`. Each record includes a UTC timestamp, session ID, event name, and duration in milliseconds. `bot.py` only places the probes in the pipeline.
3. **Why changed**: Timing code and timing data are separate from the voice pipeline. JSONL records can be searched or analyzed later without mixing performance data with candidate data.
4. **How this can break**: The latency file grows over time and must eventually be rotated or archived. It is ignored by Git and is not a replacement for production monitoring.

## Step 9: Limit and Clear Frontend Transcript History

1. **Before**: `App.jsx` kept every transcript message in React state forever and did not clear the transcript when a new connection started or when a user disconnected.
2. **After**: The frontend keeps only the latest 100 transcript messages and clears the transcript when connecting or disconnecting.
3. **Why changed**: Limiting the list reduces browser memory and rendering work during long conversations. Clearing it prevents a later user of the same browser tab from seeing an earlier conversation.
4. **How this can break**: Messages older than the latest 100 are intentionally removed from the visible browser transcript. They are not deleted from any backend or database records.

## Step 10: Pin Dependency Versions and Remove Public STUN for Local Testing

1. **Before**: Backend dependencies in `requirements.txt` were unpinned, frontend dependencies used caret ranges, and `App.jsx` always configured Google's public STUN server.
2. **After**: Pinned the backend packages to the installed versions (`pipecat-ai==1.18.0`, `python-dotenv==1.2.4`, and `loguru==0.7.3`). Pinned the frontend direct dependencies to the versions recorded in `package-lock.json`. Removed the public STUN configuration from the local `SmallWebRTCTransport` setup.
3. **Why changed**: Fixed versions make installations and debugging reproducible. Local browser-to-backend testing does not need an external STUN service, so removing it reduces an unnecessary network dependency.
4. **How this can break**: A future Pipecat or frontend update will require intentionally changing the pinned versions. Without STUN, WebRTC may not connect when the browser and backend are on different networks; STUN/TURN should be added for that deployment case.
