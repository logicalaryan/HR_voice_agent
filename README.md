# HR AI Voice Agent

A real-time conversational HR screening voice agent built with **Pipecat**, **Deepgram**, **Google Gemini**, **Silero VAD**, and **SmallWebRTC**, paired with a **React + Vite** web client. The agent ("Alex") conducts natural English-only screening interviews, validates and stores candidate answers and follow-up schedules in SQLite, tracks latency metrics, and supports resuming paused sessions.

> **Reliability Note:** Make sure to add **retries, fallbacks, timeouts, and graceful error handling for every component of the pipeline** (WebRTC transport, VAD, STT, LLM, TTS, and tool calls/database). This project currently implements bounded reconnect backoff and session-save fallback for Deepgram STT and an audio watchdog on the WebRTC frontend—extend similar retry/fallback strategies to the LLM, TTS, and external integrations for production use.

---

## Tech Stack

| Layer | Technology | Details |
| --- | --- | --- |
| **Voice Orchestration** | [Pipecat](https://github.com/pipecat-ai/pipecat) (`1.18.0`) | Real-time frame-based audio pipeline (`webrtc`, `deepgram`, `google`, `silero`, `runner`) |
| **Transport** | SmallWebRTC | `SmallWebRTCTransport` (backend) & `@pipecat-ai/small-webrtc-transport` (`1.11.4`) |
| **VAD** | Silero VAD | `SileroVADAnalyzer` for user speech start/stop detection |
| **Speech-to-Text (STT)** | Deepgram | `nova-3-general` (`en-US`, 16 kHz) |
| **LLM** | Google Gemini | `GoogleLLMService` (default: `gemini-3.5-flash-lite`) with function calling |
| **Text-to-Speech (TTS)** | Deepgram Aura | `aura-2-thalia-en` (24 kHz) |
| **Backend API** | FastAPI | Served by Pipecat's runner on port `7860` (+ `GET /api/interview-sessions/{session_id}`) |
| **Database** | SQLite | Stores `candidate_profiles`, `interview_answers`, `interview_schedules`, and `interview_sessions` |
| **Observability** | Loguru + Pipecat Metrics | Built-in `ServiceMetricsObserver` & `UserBotLatencyObserver` logged to `latency.jsonl` |
| **Config** | `python-dotenv` | Loads API keys and model settings from `hr-agent/.env` |
| **Frontend** | React (`19.3.1`) + Vite (`6.4.6`) | `@pipecat-ai/client-js` (`1.18.0`) on port `5173`, proxying `/api` to `localhost:7860` |

---

## How the Pipeline Works

Every voice session builds the following Pipecat pipeline inside `hr-agent/bot.py`:

```text
transport.input()              # Incoming WebRTC audio (16 kHz)
  └─> DeepgramSTTService       # Streams speech to text (nova-3-general, en-US)
        └─> EnglishTranscriptGuard   # Blocks non-English transcripts before they reach Gemini
              └─> context_aggregator.user()  # Silero VAD + turns user speech into LLM context
                    └─> GoogleLLMService     # Gemini generates 1–3 sentence replies & tool calls
                          └─> DeepgramTTSService   # Converts reply text to audio (24 kHz)
                                └─> transport.output()           # Streams audio back over WebRTC
                                      └─> context_aggregator.assistant()  # Saves assistant turn
```

### Supporting Components

- **Interview Flow (`hr-agent/interview_flow.py`, `prompts.py`)**: Guides Gemini through screening topics (background/experience, availability/notice period, work authorization/location, compensation) one question at a time and blocks duplicate questions.
- **Tool Calling & Validation (`hr-agent/schemas.py`, `tools.py`, `validate.py`)**: Exposes `record_interview_answer` and `schedule_follow_up_interview` to Gemini. Every argument from the LLM is treated as untrusted and validated (length, English-only text, relevance, ISO-8601 timezone for scheduling, email format) before writing to SQLite.
- **Language Guard (`hr-agent/language_guard.py`)**: Drops non-English final transcripts downstream and notifies both the candidate (via TTS) and the browser UI to continue in English.
- **Failure Handling & Resume (`hr-agent/failure_handler.py`, `resume_api.py`)**: On Deepgram STT connection errors, retries reconnection with exponential backoff (up to `max_failures=3`). After repeated failures, saves a text-only snapshot of the conversation to SQLite (`interview_sessions`), notifies the user, and ends the call gracefully. Users can resume later using the saved session ID.
- **Latency Logging (`hr-agent/latency.py`)**: Records service latency, usage, and user-to-bot turnaround timings asynchronously to `hr-agent/latency.jsonl`.

---

## Project Structure

```text
hr-agent/
├── bot.py                # Main Pipecat pipeline & WebRTC runner entry point
├── db.py                 # SQLite schema, migrations, and CRUD helpers
├── failure_handler.py    # STT failure retry/backoff & session snapshot saver
├── interview_flow.py     # Screening flow rules & duplicate-question detection
├── language_guard.py     # English-only transcript filter
├── latency.py            # Pipecat metrics observers -> latency.jsonl
├── prompts.py            # HR interviewer system prompt ("Alex")
├── resume_api.py         # FastAPI route to inspect saved interview sessions
├── schemas.py            # Gemini function/tool schemas
├── tools.py              # Tool handlers for recording answers & scheduling
├── validate.py           # Validation rules for untrusted LLM tool inputs
├── requirements.txt      # Python dependencies
├── .env.example          # Environment variable template
└── frontend/             # React + Vite browser client
    ├── package.json
    ├── vite.config.js
    └── src/App.jsx
```

---

## Prerequisites

- **Python 3.10+** (virtual environment recommended)
- **Node.js 18+** and **npm**
- A **Deepgram API key** (used for both STT and TTS)
- A **Google Gemini API key**
- A browser with microphone access

---

## Installation

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd ai-voice/hr-agent
```

### 2. Set up the Python backend

```bash
python -m venv .venv
```

Activate the virtual environment:

- **Windows (PowerShell):**
  ```powershell
  .venv\Scripts\Activate.ps1
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```

Install dependencies:

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy `.env.example` to `.env` inside `hr-agent/` and fill in your API keys:

```bash
cp .env.example .env
```

```env
DEEPGRAM_API_KEY=your_deepgram_api_key
DEEPGRAM_TTS_VOICE=aura-2-thalia-en
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
DB_PATH=hr_agent.db
```

### 4. Set up the React frontend

```bash
cd frontend
npm install
```

---

## Running the Project

Start the backend and frontend in two separate terminals.

### Terminal 1 — Backend (Pipecat WebRTC server on port `7860`)

```bash
cd hr-agent
# Activate .venv first if not already active
python bot.py -t webrtc
```

### Terminal 2 — Frontend (Vite dev server on port `5173`)

```bash
cd hr-agent/frontend
npm run dev
```

Open **http://localhost:5173** in your browser, click **Connect**, allow microphone access, and start speaking. To continue a paused interview, paste its session ID into **Saved session ID** and click **Resume**.

---

## Using This Setup in Your Own Project

1. Copy the `hr-agent/` directory into your project (or integrate `bot.py` and the helper modules into your existing Python backend).
2. Replace `prompts.py`, `interview_flow.py`, `schemas.py`, `tools.py`, and `validate.py` with your own domain prompt, tool schemas, and validation logic.
3. Point your frontend's API proxy (see `hr-agent/frontend/vite.config.js`) to your backend host/port where `/api/offer` and `/api/interview-sessions/{session_id}` are served.
4. Keep retry, timeout, and fallback handlers around **every** pipeline stage (transport, VAD, STT, LLM, TTS, and tools/DB) before deploying to production.
