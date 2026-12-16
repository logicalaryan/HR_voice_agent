Browser (React) ──WebRTC──► SmallWebRTCTransport.input()
                                   │
                              Silero VAD
                                   │
                                  STT
                                   │
                        context_aggregator.user()
                                   │
                         LLM (+ function calls → tools.py → SQLite)
                                   │
                                  TTS
                                   │
Browser ◄──WebRTC── SmallWebRTCTransport.output()
                                   │
                       context_aggregator.assistant()