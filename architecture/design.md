hr-agent/
├─ bot.py        # pipeline: transport → STT → LLM → TTS, event handlers
├─ prompts.py    # HR system prompt (screening questions, tone, rules)
├─ tools.py      # function calls: save_candidate_answer, schedule_interview
├─ .env          # GROQ_API_KEY, DEEPGRAM_API_KEY
├─ db.py         # SQLite (only if you store candidates/answers)
└─ frontend/     # Vite + React app (mic button, transcript, connect)