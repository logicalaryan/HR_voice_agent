# HR AI Voice Agent — Change History

## Step 1: Scaffold the HR Voice Agent

1. **Before**: The repository contained planning and documentation folders but no application code.
2. **After**: Created `hr-agent/` with the Python backend, React/Vite frontend, SQLite database layer, environment files, prompts, tools, and requirements.
3. **Why changed**: Created the first working structure for a browser-based HR screening voice agent.
4. **How this can break**: Missing API keys or missing dependencies will prevent the voice pipeline from starting.

## Step 2: Build the Pipecat Voice Pipeline

1. **Before**: The application had no complete connection between the browser and AI services.
2. **After**: `bot.py` connects `SmallWebRTCTransport`, Silero VAD, Deepgram STT, Google Gemini LLM, Deepgram TTS, and the context aggregators.
3. **Why changed**: This creates the complete audio-to-AI-to-audio flow.
4. **How this can break**: A provider API failure or an incompatible Pipecat API can stop the pipeline.

## Step 3: Align the Pipeline with Current Pipecat APIs

1. **Before**: The pipeline used outdated context-aggregator and tool-call patterns.
2. **After**: Updated the pipeline to use `LLMContextAggregatorPair`, `LLMRunFrame`, current tool argument handling, and the current frontend transcript callbacks.
3. **Why changed**: Updated the backend and frontend to match the installed Pipecat/RTVI APIs.
4. **How this can break**: Future Pipecat upgrades may rename APIs again.

## Step 4: Make Audio Sample Rates Explicit

1. **Before**: Audio input and output sample rates relied on defaults.
2. **After**: Set input/STT audio to `16000` Hz and output/TTS audio to `24000` Hz in the STT service, TTS service, pipeline, and transport configuration.
3. **Why changed**: Consistent audio rates reduce the risk of cracking, gaps, or incorrect audio timing.
4. **How this can break**: A future provider or transport may require different rates and would need coordinated changes.

## Step 5: Report Browser Audio and Connection Errors

1. **Before**: Browser audio playback errors were silently ignored, and the UI could remain connected after a client error.
2. **After**: `App.jsx` reports audio playback errors and changes the UI status to `disconnected` when the client reports an error.
3. **Why changed**: Users need to know when the browser cannot play audio or the connection has failed.
4. **How this can break**: Browser autoplay restrictions may still require the user to reconnect or grant permission.

## Step 6: Fix Database Environment Loading

1. **Before**: `db.py` selected `DB_PATH` before `.env` was loaded, so a custom database path could be ignored.
2. **After**: `db.py` loads `.env` before reading `DB_PATH` and resolves relative paths from the `hr-agent` folder.
3. **Why changed**: The database should use the path configured by the user.
4. **How this can break**: SQLite will fail if the configured folder does not exist or is not writable.

## Step 7: Separate LLM Schemas from Tool Handlers

1. **Before**: `tools.py` contained both tool handlers and Pipecat function schemas.
2. **After**: Created `schemas.py` for `FunctionSchema`, `ToolsSchema`, and `HR_TOOLS`. `tools.py` contains the tool handlers.
3. **Why changed**: Separates the LLM tool contract from the application behavior.
4. **How this can break**: Renaming a handler without updating `schemas.py` can break tool calls.

## Step 8: Validate Untrusted Gemini Input

1. **Before**: Gemini arguments were converted to strings and could be saved without checking.
2. **After**: Added validation for required names, questions, answers, English text, answer length, interview relevance, email format, interview time, and notes.
3. **Why changed**: LLM output is untrusted input and must be checked before database writes.
4. **How this can break**: Keyword-based relevance checks may reject an unusual but valid answer.

## Step 9: Move Validation Rules into `validate.py`

1. **Before**: Validation rules were mixed with tool handlers in `tools.py`.
2. **After**: Created `validate.py` for validation constants and functions. `tools.py` now calls validators, writes accepted values, and returns results.
3. **Why changed**: Keeps validation policy separate from tool execution logic.
4. **How this can break**: Removing or renaming an imported validator can stop the backend from importing.

## Step 10: Limit and Clear Frontend Transcripts

1. **Before**: `App.jsx` kept every transcript message forever and did not clear old messages between sessions.
2. **After**: Keeps only the latest 100 messages and clears the transcript when connecting or disconnecting.
3. **Why changed**: Prevents long conversations from using unnecessary browser memory and prevents old users' messages appearing in a reused browser tab.
4. **How this can break**: Messages older than the latest 100 are removed from the visible browser transcript.

## Step 11: Pin Dependencies and Remove Public STUN Locally

1. **Before**: Backend and frontend dependency versions were not exact, and the frontend always used Google's public STUN server.
2. **After**: Pinned the direct backend and frontend dependency versions and removed the public STUN configuration from local `SmallWebRTCTransport`.
3. **Why changed**: Exact versions make debugging reproducible, and local testing does not need an external STUN dependency.
4. **How this can break**: Without STUN/TURN, WebRTC may fail across different networks. Add appropriate ICE servers for remote deployment.

## Step 12: Improve the HR Interviewer Personality

1. **Before**: The prompt defined Alex as friendly but did not fully describe the desired human interview style.
2. **After**: Updated `prompts.py` with warm, approachable, patient, empathetic, curious, and natural interviewer behavior.
3. **Why changed**: Gives Gemini clearer instructions for a comfortable human-like interview.
4. **How this can break**: The model may still sound brief or vary its tone because voice responses are intentionally limited.

## Step 13: Add Latency Measurement

1. **Before**: The project did not show where STT, Gemini, or TTS delays occurred.
2. **After**: Added `latency.py` and pipeline probes for user stop, final STT, first Gemini response, and first TTS audio.
3. **Why changed**: Measures each stage so the slowest part can be identified instead of guessed.
4. **How this can break**: The first TTS timestamp measures backend audio creation, not the exact moment audio is heard in the browser.

## Step 14: Store Detailed Latency Records Safely

1. **Before**: Timing data was mixed with terminal output and earlier instrumentation could write once for every TTS audio frame.
2. **After**: `latency.py` stores one JSON record per stage in `latency.jsonl`, including UTC timestamp, session ID, turn ID, event, duration, elapsed session time, and status. It records only the first TTS frame per response.
3. **Why changed**: Makes logs readable without adding disk and terminal work for every live audio chunk.
4. **How this can break**: Old `latency.jsonl` records may use an older format. Archive old measurements before comparing a new session.
