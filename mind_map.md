# HR AI Voice Agent — Interview Mind Map

## 1. Big picture

This project is a voice-based HR screening assistant.

The user speaks in the browser. The application:

```text
Browser microphone
        |
        v
WebRTC connection
        |
        v
Speech-to-text: Deepgram
        |
        v
HR conversation logic: Gemini
        |
        +--> Save answers or schedule interview in SQLite
        |
        v
Text-to-speech: Deepgram
        |
        v
Browser speaker
```

Simple interview explanation:

> This is an HR voice agent. The React frontend connects to the Python backend using WebRTC. The backend converts speech to text, sends the text to Gemini with an HR prompt, saves important information in SQLite through function tools, converts the response back to speech, and streams the audio to the browser.

## 2. Project folder map

```text
ai-voice/
|
|-- hr-agent/              Main application
|   |-- bot.py             Builds and runs the voice pipeline
|   |-- prompts.py         Contains the HR assistant instructions
|   |-- tools.py           Gives the AI actions it can call
|   |-- db.py              Creates and writes to the SQLite database
|   |-- .env               Private configuration and API keys
|   |-- .env.example       Safe example of required configuration
|   |-- requirements.txt   Python dependencies
|   |-- hr_agent.db        SQLite database file
|   |
|   `-- frontend/          Browser application
|       |-- src/App.jsx    Main React user interface and WebRTC client
|       |-- src/main.jsx   React entry point
|       |-- src/App.css    User interface styling
|       |-- index.html      HTML page shell
|       |-- vite.config.js  Development server and API proxy settings
|       |-- package.json    Frontend dependencies and commands
|       |-- package-lock.json Locked frontend dependency versions
|       `-- dist/           Built frontend files for deployment
|
|-- architecture/          System design documents
|-- agents/                Instructions for how the project should be developed
|-- user/                  User requirements and project rules
|-- steps/                 History of changes made to the project
|-- errors/                Previously recorded errors
|-- explaination/          Notes and doubts about the project
|-- .github/               GitHub-related configuration
|-- error_voice            Simple list of discovered problems
`-- mind_map.md            This interview explanation map
```

## 3. Main backend files

### `hr-agent/bot.py`

Role: Main backend pipeline and application entry point.

What it does:

- Loads environment settings.
- Checks that the Deepgram and Gemini API keys exist.
- Creates the Deepgram speech-to-text service.
- Creates the Gemini language model service.
- Creates the Deepgram text-to-speech service.
- Loads the HR prompt and available tools.
- Connects all services into one Pipecat pipeline.
- Starts the pipeline when a WebRTC client connects.
- Cancels the pipeline when the client disconnects.

Pipeline order:

```text
transport.input()
    -> Deepgram STT
    -> user context aggregator
    -> Gemini LLM
    -> Deepgram TTS
    -> transport.output()
    -> assistant context aggregator
```

Interview explanation:

> `bot.py` is the conductor of the application. It creates each voice service and connects them in the correct order. It also handles browser connections and starts the first assistant response.

### `hr-agent/prompts.py`

Role: Defines the assistant's behavior.

What it contains:

- The assistant's name and role.
- Rules for short spoken answers.
- The HR screening conversation flow.
- Instructions to ask one question at a time.
- Instructions to save answers and schedule interviews.

Interview explanation:

> `prompts.py` contains the business behavior of the HR agent. It tells the language model how to speak and which questions to ask.

### `hr-agent/tools.py`

Role: Defines actions the Gemini model can request.

Available actions:

- `save_candidate_answer`: saves a candidate's answer.
- `schedule_interview`: saves a follow-up interview.

Each tool:

1. Receives arguments from the language model.
2. Calls the matching function in `db.py`.
3. Logs the result.
4. Sends a result back to the language model.

Interview explanation:

> `tools.py` is the bridge between the AI and the database. The AI can decide that an answer should be saved or an interview should be scheduled, but the tool handler performs the actual database operation.

### `hr-agent/db.py`

Role: Database access layer.

What it does:

- Opens the SQLite database.
- Creates the `candidate_answers` table.
- Creates the `interviews` table.
- Saves screening answers.
- Saves scheduled interviews.
- Adds UTC timestamps to saved records.

Interview explanation:

> `db.py` keeps database code separate from voice and AI code. This makes it easier to change the database later without rewriting the conversation pipeline.

### `hr-agent/.env`

Role: Stores local configuration and private API keys.

Typical settings include:

- Deepgram API key.
- Deepgram voice name.
- Gemini API key.
- Gemini model name.
- SQLite database path.

Interview explanation:

> The `.env` file keeps configuration outside the source code. API keys should not be hardcoded or committed to a public repository.

### `hr-agent/.env.example`

Role: Safe configuration template.

It shows which environment variables are required without containing real secrets.

### `hr-agent/requirements.txt`

Role: Lists Python packages required by the backend, including Pipecat, WebRTC, Deepgram, Google services, Silero VAD, dotenv, and logging.

## 4. Frontend files

### `hr-agent/frontend/src/App.jsx`

Role: Main browser interface.

What it does:

- Creates the Pipecat client.
- Uses the Small WebRTC transport.
- Connects to the backend endpoint `/api/offer`.
- Requests microphone access.
- Plays the assistant's audio track.
- Shows connection status.
- Shows live candidate and HR-agent transcripts.
- Allows the user to connect, disconnect, mute, and unmute.
- Displays connection and bot errors.

Interview explanation:

> `App.jsx` is the frontend controller. It manages the WebRTC connection, microphone controls, speaker audio, transcript display, and user-visible errors.

### `hr-agent/frontend/src/main.jsx`

Role: Starts the React application.

It finds the HTML root element, renders `App`, and loads the CSS file.

### `hr-agent/frontend/src/App.css`

Role: Controls the visual appearance of the frontend, including layout, buttons, status badges, transcript area, and errors.

### `hr-agent/frontend/index.html`

Role: Basic HTML page shell.

It provides the `root` element where React is rendered and loads `src/main.jsx`.

### `hr-agent/frontend/vite.config.js`

Role: Vite development configuration.

It enables the React plugin and proxies frontend `/api` requests to the Python backend at `http://localhost:7860`.

### `hr-agent/frontend/package.json`

Role: Describes the frontend project, dependencies, and commands such as development, build, and preview.

### `hr-agent/frontend/package-lock.json`

Role: Locks exact frontend dependency versions so installations are repeatable.

### `hr-agent/frontend/dist/`

Role: Contains the production-built frontend output. It is generated from the source files and is not the main place to edit the UI.

## 5. Documentation folders

### `architecture/`

- `architect.md`: Shows the data flow from browser audio through STT, LLM, tools, TTS, and back to the browser.
- `tech.md`: Lists the chosen technology stack and possible future alternatives.
- `design.md`: Describes the intended project structure.

### `agents/agent.md`

Contains development rules, reading order, architecture rules, and instructions about asking before executing code.

### `user/users.md`

Contains the user's project requirements, such as using free or local tools, documenting changes, and recording errors.

### `steps/step.md`

Records what was changed in each development step, why it changed, and how it might fail.

### `errors/error.md`

Contains previously recorded errors and short explanations of those errors.

### `explaination/doubts.md`

Intended for questions, doubts, or explanations about the project.

## 6. Important interview concepts

### WebRTC

WebRTC carries live microphone audio from the browser to the backend and carries assistant audio back to the browser.

### STT

Speech-to-text converts the candidate's voice into text so the language model can understand it.

### LLM

The language model decides what the HR agent should say next and when it should use a tool.

### TTS

Text-to-speech converts the HR agent's text response into audio.

### VAD

Voice activity detection helps identify when the candidate is speaking and when the candidate has stopped speaking.

### SQLite

SQLite is a small file-based database. It stores candidate answers and scheduled interviews without requiring a separate database server.

### Function calling

Function calling lets the AI request a structured action, such as saving an answer. The Python application validates the request and performs the action.

## 7. One-minute interview answer

> I built a browser-based HR voice screening agent. The React frontend uses Pipecat's WebRTC client to send microphone audio to a Python backend. In `bot.py`, I connect WebRTC, Deepgram speech-to-text, Gemini, and Deepgram text-to-speech into one pipeline. `prompts.py` defines the HR conversation rules, while `tools.py` exposes actions for saving answers and scheduling interviews. Those actions call `db.py`, which stores the information in SQLite. The frontend displays the connection status, audio, transcripts, and errors. The architecture and project folders document the data flow, requirements, implementation steps, and known errors.
