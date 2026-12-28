import { useEffect, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import { SmallWebRTCTransport } from "@pipecat-ai/small-webrtc-transport";

export default function App() {
  const [status, setStatus] = useState("disconnected");
  const [isMicMuted, setIsMicMuted] = useState(false);
  const [transcript, setTranscript] = useState([]);
  const [error, setError] = useState("");
  const [resumeSessionId, setResumeSessionId] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [serviceHealth, setServiceHealth] = useState({
    backend: "waiting",
    stt: "waiting",
    gemini: "waiting",
    tts: "waiting",
  });
  const overallStatus =
    status === "connected" &&
    Object.values(serviceHealth).some((value) => value === "unavailable")
      ? "degraded"
      : status;

  const clientRef = useRef(null);
  const audioRef = useRef(null);
  const audioTrackRef = useRef(null);
  const audioWatchdogRef = useRef(null);
  const audioMuteTimerRef = useRef(null);
  const heartbeatWatchdogRef = useRef(null);
  const lastHeartbeatRef = useRef(0);
  const lastBotAudioRef = useRef(0);
  const botAudioSeenRef = useRef(false);
  const botSpeakingRef = useRef(false);

  const stopHeartbeatWatchdog = () => {
    if (heartbeatWatchdogRef.current) {
      window.clearInterval(heartbeatWatchdogRef.current);
      heartbeatWatchdogRef.current = null;
    }
  };

  const startHeartbeatWatchdog = () => {
    stopHeartbeatWatchdog();
    lastHeartbeatRef.current = Date.now();
    heartbeatWatchdogRef.current = window.setInterval(() => {
      if (Date.now() - lastHeartbeatRef.current > 12000) {
        stopHeartbeatWatchdog();
        setServiceState("backend", "unavailable");
        reportWebRTCFailure(
          "The backend stopped responding for 12 seconds. The agent connection was closed."
        );
      }
    }, 2000);
  };

  const stopWebRTCAudioWatchdog = () => {
    if (audioWatchdogRef.current) {
      window.clearInterval(audioWatchdogRef.current);
      audioWatchdogRef.current = null;
    }
    if (audioMuteTimerRef.current) {
      window.clearTimeout(audioMuteTimerRef.current);
      audioMuteTimerRef.current = null;
    }
    audioTrackRef.current = null;
    botSpeakingRef.current = false;
    botAudioSeenRef.current = false;
  };

  const reportWebRTCFailure = (message) => {
    stopWebRTCAudioWatchdog();
    stopHeartbeatWatchdog();
    clearAudioOutput();
    setStatus("disconnected");
    setIsMicMuted(false);
    setError(message);
    clientRef.current?.disconnect().catch(() => {});
  };

  const startWebRTCAudioWatchdog = (track) => {
    stopWebRTCAudioWatchdog();
    audioTrackRef.current = track;
    lastBotAudioRef.current = Date.now();
    botAudioSeenRef.current = false;

    const reportIfStillMuted = () => {
      if (audioTrackRef.current?.muted) {
        reportWebRTCFailure(
          "WebRTC audio stopped for 10 seconds. The agent connection was closed."
        );
      }
    };

    track.onended = () => {
      reportWebRTCFailure("WebRTC audio ended. The agent connection was closed.");
    };
    track.onmute = () => {
      if (audioMuteTimerRef.current) window.clearTimeout(audioMuteTimerRef.current);
      audioMuteTimerRef.current = window.setTimeout(reportIfStillMuted, 10000);
    };
    track.onunmute = () => {
      if (audioMuteTimerRef.current) {
        window.clearTimeout(audioMuteTimerRef.current);
        audioMuteTimerRef.current = null;
      }
    };

    audioWatchdogRef.current = window.setInterval(() => {
      if (track.readyState === "ended") {
        reportWebRTCFailure("WebRTC audio ended. The agent connection was closed.");
        return;
      }

      // Only check for silent received audio while the bot is expected to speak.
      // This avoids treating a normal pause between interview questions as an error.
      if (
        botSpeakingRef.current &&
        botAudioSeenRef.current &&
        Date.now() - lastBotAudioRef.current > 10000
      ) {
        setServiceState("tts", "unavailable");
        reportWebRTCFailure(
          "WebRTC received no agent audio for 10 seconds. The agent connection was closed."
        );
      }
    }, 2000);
  };

  const clearAudioOutput = () => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    audio.srcObject = null;
    audio.load();
  };

  const clearDisconnectedSession = () => {
    stopWebRTCAudioWatchdog();
    clearAudioOutput();
    setStatus("disconnected");
    setIsMicMuted(false);
    setTranscript([]);
    setServiceHealth({ backend: "disconnected", stt: "disconnected", gemini: "disconnected", tts: "disconnected" });
  };

  const resetServiceHealth = () => {
    setServiceHealth({ backend: "waiting", stt: "waiting", gemini: "waiting", tts: "waiting" });
  };

  const setServiceState = (service, state) => {
    setServiceHealth((previous) => ({ ...previous, [service]: state }));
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
          resetServiceHealth();
          startHeartbeatWatchdog();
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
            startWebRTCAudioWatchdog(track);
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
        onClientBotAudioLevel: (level) => {
          if (Number(level) > 0.01) {
            lastBotAudioRef.current = Date.now();
            botAudioSeenRef.current = true;
            setServiceState("tts", "healthy");
          }
        },
        onUserInput: (data) => {
          if (data?.final && data?.text?.trim()) {
            setError("");
            setServiceState("stt", "healthy");
            const text = data.text.trim();
            const normalized = text.toLowerCase().replace(/\s+/g, " ");
            setTranscript((prev) => {
              const last = prev[prev.length - 1];
              const lastNormalized = last?.text
                ?.toLowerCase()
                .replace(/\s+/g, " ");
              if (last?.speaker === "Candidate" && lastNormalized === normalized) {
                return prev;
              }
              return [...prev, { speaker: "Candidate", text }].slice(-100);
            });
          }
        },
        onBotOutput: (data) => {
          if (
            (!data?.spoken_status || data.spoken_status === "new") &&
            data?.text?.trim()
          ) {
            setServiceState("gemini", "healthy");
            setServiceState("tts", "healthy");
            setTranscript((prev) => [
              ...prev,
              { speaker: "HR Agent", text: data.text.trim() },
            ].slice(-100));
          }
        },
        onBotLlmStarted: () => setServiceState("gemini", "working"),
        onBotTtsStarted: () => {
          botSpeakingRef.current = true;
          setServiceState("tts", "working");
        },
        onBotTtsStopped: () => {
          botSpeakingRef.current = false;
          setServiceState("tts", "healthy");
        },
        onBotStartedSpeaking: () => {
          botSpeakingRef.current = true;
        },
        onBotStoppedSpeaking: () => {
          botSpeakingRef.current = false;
        },
        onServerMessage: (data) => {
          if (data?.event === "heartbeat") {
            lastHeartbeatRef.current = Date.now();
            setServiceState("backend", "healthy");
          }
          if (data?.event === "session_id" && data?.session_id) {
            setSessionId(data.session_id);
          }
          if (data?.event === "service_health" && data?.services) {
            setServiceHealth((previous) => ({
              ...previous,
              ...data.services,
            }));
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
          const normalizedSource = String(source || "").toLowerCase();
          if (normalizedSource.includes("stt")) setServiceState("stt", "unavailable");
          if (normalizedSource.includes("tts")) setServiceState("tts", "unavailable");
          if (normalizedSource.includes("llm") || normalizedSource.includes("gemini")) {
            setServiceState("gemini", "unavailable");
          }
          if (normalizedSource === "pipeline") {
            setServiceHealth((previous) => ({
              ...previous,
              stt: previous.stt === "healthy" ? previous.stt : "unavailable",
              gemini: previous.gemini === "healthy" ? previous.gemini : "unavailable",
              tts: previous.tts === "healthy" ? previous.tts : "unavailable",
            }));
          }
          setError(details ? `${errText} (${details})` : errText);
          if (errorData.fatal || errorData.retryable === false) {
            clearDisconnectedSession();
          }
        },
      },
    });

    clientRef.current = client;

    return () => {
      stopWebRTCAudioWatchdog();
      stopHeartbeatWatchdog();
      clearAudioOutput();
      client.disconnect().catch(() => {});
    };
  }, []);

  const handleConnect = async () => {
    if (!clientRef.current) return;
    setTranscript([]);
    setError("");
    resetServiceHealth();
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
    resetServiceHealth();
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
        <span className={`badge ${overallStatus}`}>System: {overallStatus}</span>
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

      {sessionId && (
        <p className="session-id">
          Session ID: <code>{sessionId}</code>
        </p>
      )}

      <section className="health-box" aria-label="Service health">
        <strong>Service health</strong>
        <span>WebRTC: {status}</span>
        <span>Backend: {serviceHealth.backend}</span>
        <span>STT: {serviceHealth.stt}</span>
        <span>Gemini: {serviceHealth.gemini}</span>
        <span>TTS: {serviceHealth.tts}</span>
      </section>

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
