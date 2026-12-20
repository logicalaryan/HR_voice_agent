import { useEffect, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import { SmallWebRTCTransport } from "@pipecat-ai/small-webrtc-transport";

export default function App() {
  const [status, setStatus] = useState("disconnected");
  const [isMicMuted, setIsMicMuted] = useState(false);
  const [transcript, setTranscript] = useState([]);
  const [error, setError] = useState("");
  const [resumeSessionId, setResumeSessionId] = useState("");

  const clientRef = useRef(null);
  const audioRef = useRef(null);

  const clearAudioOutput = () => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    audio.srcObject = null;
    audio.load();
  };

  const clearDisconnectedSession = () => {
    clearAudioOutput();
    setStatus("disconnected");
    setIsMicMuted(false);
    setTranscript([]);
  };

  useEffect(() => {
    const client = new PipecatClient({
      transport: new SmallWebRTCTransport(),
      enableCam: false,
      enableMic: true,
      callbacks: {
        onConnected: () => {
          setStatus("connected");
          setError("");
        },
        onDisconnected: () => {
          clearDisconnectedSession();
        },
        onTransportStateChanged: (transportState) => {
          if (transportState === "error") {
            clearDisconnectedSession();
            setError("The connection to the voice agent was lost.");
          } else if (transportState === "disconnected") {
            clearDisconnectedSession();
          }
        },
        onTrackStarted: (track, participant) => {
          if (!participant?.local && track.kind === "audio" && audioRef.current) {
            const audio = audioRef.current;
            audio.srcObject = new MediaStream([track]);
            audio.play().catch((playError) => {
              console.error("Browser audio playback failed:", playError);
              setError(
                "The browser blocked assistant audio. Click Connect again or allow audio playback."
              );
            });
          }
        },
        onUserInput: (data) => {
          if (data?.final && data?.text?.trim()) {
            setError("");
            setTranscript((prev) => [
              ...prev,
              { speaker: "Candidate", text: data.text.trim() },
            ].slice(-100));
          }
        },
        onBotOutput: (data) => {
          if (
            (!data?.spoken_status || data.spoken_status === "new") &&
            data?.text?.trim()
          ) {
            setTranscript((prev) => [
              ...prev,
              { speaker: "HR Agent", text: data.text.trim() },
            ].slice(-100));
          }
        },
        onError: (msg) => {
          const errorData = msg?.data || {};
          const statusCode = errorData.code || msg?.code || msg?.status_code;
          const source = errorData.source || msg?.source;
          const errText =
            errorData.error ||
            errorData.message ||
            msg?.message ||
            "Connection or bot error";
          const details = [
            source,
            statusCode ? `code ${statusCode}` : null,
          ].filter(Boolean).join(", ");
          setError(details ? `${errText} (${details})` : errText);
          if (errorData.fatal || errorData.retryable === false) {
            clearDisconnectedSession();
          }
        },
      },
    });

    clientRef.current = client;

    return () => {
      clearAudioOutput();
      client.disconnect().catch(() => {});
    };
  }, []);

  const handleConnect = async () => {
    if (!clientRef.current) return;
    setTranscript([]);
    setError("");
    setStatus("connecting");
    try {
      await clientRef.current.connect({
        webrtcRequestParams: {
          endpoint: "/api/offer",
        },
      });
    } catch (err) {
      setError(err?.message || "Failed to connect to HR agent");
      setStatus("disconnected");
    }
  };

  const handleDisconnect = async () => {
    if (!clientRef.current) return;
    await clientRef.current.disconnect();
    setTranscript([]);
    setStatus("disconnected");
  };

  const handleResume = async () => {
    const sessionId = resumeSessionId.trim();
    if (!sessionId || !clientRef.current) {
      setError("Enter a saved session ID first.");
      return;
    }

    setTranscript([]);
    setError("");
    setStatus("connecting");
    try {
      const response = await fetch(
        `/api/interview-sessions/${encodeURIComponent(sessionId)}`
      );
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Saved interview session not found.");
      }
      await clientRef.current.connect({
        webrtcRequestParams: {
          endpoint: "/api/offer",
          requestData: { resume_session_id: sessionId },
        },
      });
    } catch (err) {
      setError(err?.message || "Could not resume the interview");
      setStatus("disconnected");
    }
  };

  const handleToggleMic = () => {
    if (!clientRef.current || status !== "connected") return;
    const nextMuted = !isMicMuted;
    clientRef.current.enableMic(!nextMuted);
    setIsMicMuted(nextMuted);
  };

  return (
    <main className="container">
      <header className="header">
        <h1>HR AI Voice Agent</h1>
        <span className={`badge ${status}`}>{status}</span>
      </header>

      <div className="controls">
        {status !== "connected" ? (
          <>
            <button
              className="btn primary"
              onClick={handleConnect}
              disabled={status === "connecting"}
            >
              {status === "connecting" ? "Connecting..." : "Connect"}
            </button>
            <input
              className="session-input"
              value={resumeSessionId}
              onChange={(event) => setResumeSessionId(event.target.value)}
              placeholder="Saved session ID"
              aria-label="Saved session ID"
            />
            <button
              className="btn secondary"
              onClick={handleResume}
              disabled={status === "connecting"}
            >
              Resume
            </button>
          </>
        ) : (
          <>
            <button className="btn danger" onClick={handleDisconnect}>
              Disconnect
            </button>
            <button className="btn secondary" onClick={handleToggleMic}>
              {isMicMuted ? "Unmute Mic" : "Mute Mic"}
            </button>
          </>
        )}
      </div>

      {error && <p className="error">{error}</p>}

      <section className="transcript-box">
        <h2>Live Transcript</h2>
        {transcript.length === 0 ? (
          <p className="empty">
            Click Connect and start speaking to begin your HR screening.
          </p>
        ) : (
          <ul className="transcript-list">
            {transcript.map((item, idx) => (
              <li key={idx} className="transcript-item">
                <strong>{item.speaker}:</strong> {item.text}
              </li>
            ))}
          </ul>
        )}
      </section>

      <audio ref={audioRef} autoPlay playsInline />
    </main>
  );
}
