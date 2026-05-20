# ROADMAP

The roadmap for hermes voice is divided into three phases, each building upon the previous to create a fast and efficient experiece for hermes agent.

## Phase 1: Wake Word & Connection Lifecycle ✅ Done
- [x] Integrate local wake word detection so the client listens offline and only connects on "Jarvis"
- [x] Implement dormant/wake/sleep states (WebSocket closed when idle, opens on wake word, closes after silence)

**Implemented:**
- `src/hermes_voice/wakeword_detector.py` — openwakeword ONNX inference with configurable threshold/debounce
- `src/hermes_voice/client.py` — DORMANT → CONNECTING → DORMANT state machine; energy-based silence timeout
- `models/jarvis.onnx` — bundled default wake word model ("jarvis")
- Graceful fallback to always-connected mode if wake word detector fails

## Phase 2: Desktop UX & System Integration
- [ ] Move client to system tray so no terminal window is needed
- [ ] Add a global push-to-talk hotkey to wake the assistant instantly (Or always run)
- [ ] Show visual tray icon states (dormant, listening, thinking)

## Phase 3: Local Function Calling (Not so sure about this one yet)
- [ ] Define local-action tools (open app, type text, etc.) on the Hermes agent side
- [ ] Intercept tool commands on the client and execute them natively on the desktop
