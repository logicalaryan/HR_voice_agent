"""API route for reading a saved interview session before resuming it."""

from fastapi import HTTPException
from pipecat.runner.run import app

import db


@app.get("/api/interview-sessions/{session_id}")
async def get_interview_session(session_id: str):
    session_id = session_id.strip()
    if not session_id:
        raise HTTPException(status_code=400, detail="Session ID is required.")

    session = db.load_interview_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Saved interview session not found.")

    return {
        "session_id": session["session_id"],
        "candidate_name": session["candidate_name"],
        "status": session["status"],
        "retry_count": session["retry_count"],
        "last_successful_action": session["last_successful_action"],
        "created_at": session["created_at"],
        "updated_at": session["updated_at"],
    }
