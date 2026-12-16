
## Project
HR AI voice agent built with Pipecat. Talks to the user via a web frontend now, phone (Twilio) later. Everything must stay on free tiers or local/open-source tools.

## user
read the user.md first to know what to do and what to not .

## Read order
1. `docs/architect.md` (always)
2. Other docs only if the task needs them:
   - `docs/tech.md`: chosen tools and why
   - `docs/design.md`: HR prompt rules, conversation flow, tool schemas


## Code rules
- Python 3.11+, Pipecat. Config and keys come from `.env`; never hardcode secrets.
- One codebase for web and phone. Share STT, LLM, TTS, prompts and tools through `build_pipeline(transport)`. Only the transport and sample rate differ (8 kHz for phone).
- Keep pipeline wiring in `bot.py`. Prompts go in `prompts.py`, function-call handlers in `tools.py`, SQLite access in `db.py`.
- Prefer local or free-tier services. Ask before adding any paid dependency.
- Check current Pipecat docs for package extras and API names. Don't guess them.



## execute
- after you are sure what to do  and read all the important instructions , ask me execute the  code or not .(only once) . 



