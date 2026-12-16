# HR AI Voice Agent: Tech Stack (Free)

| Layer | Choice | Notes |
|---|---|---|
| Framework | Pipecat (Python) | Open source |
| Transport (web) | SmallWebRTCTransport | Self-hosted WebRTC, no account |
| VAD / turn detection | Silero VAD + Smart Turn | Runs locally |
| STT | Groq Whisper or Deepgram Nova-3 | Free tier/credit. Fallback: local faster-whisper |
| LLM | Groq (Llama 3.3 70B) or Gemini Flash | Free tiers, low latency |
| TTS | Kokoro or Piper | Local, free forever |
| Frontend | React + Vite | `@pipecat-ai/client-js` / `client-react` |
| Data | SQLite (+ Chroma for HR policy RAG, optional) | Open source |
| Phone (later) | Twilio trial or Telnyx | `FastAPIWebsocketTransport` + `TwilioFrameSerializer`, 8 kHz |
| Hosting | Local + cloudflared/ngrok, later Oracle Cloud always-free VM | Free |

> Free tiers and credits change, so check current limits before relying on them.