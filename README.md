# Hermes Voice Client

A real-time voice interface for [Hermes Agent](https://hermes-agent.nousresearch.com/) by Nous Research.

## Overview

This is a desktop voice client that uses:
- **Deepgram** (nova-3) for speech-to-text
- **Hermes Agent** as the LLM brain
- **Deepgram TTS** for text-to-speech
- **Pipecat** for the audio pipeline
- **WebSocket** (Protobuf) for client-server communication

It has two components:
- `server.py` — runs on your host/VPS, connects to Hermes Agent and builds the audio pipeline
- `client.py` — runs on your Windows/Mac desktop, captures mic audio and plays responses

Audio flows: **Mic → WebSocket → STT → LLM → TTS → WebSocket → Speakers**

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (package manager)
- **macOS only:** PortAudio system library (`brew install portaudio`)
- A working Hermes Agent instance (or any OpenAI-compatible endpoint)
- API keys for Deepgram and Hermes Agent

## Setup

### 1. Clone and install

```bash
git clone https://github.com/Armancollab/pipecat-quickstart
cd pipecat-quickstart
uv sync --extra client  # includes pyaudio for mic/speaker (use just `uv sync` for server-only deployments)
```

### 2. Configure environment

Copy `.env.example` to `.env` and fill in your credentials:

```env
DEEPGRAM_API_KEY=your_deepgram_api_key
HERMES_API_KEY=your_hermes_api_key
HERMES_BASE_URL=http://your-hermes-ip:8642/v1
HERMES_MODEL=hermes-agent
```

## Deployment Options

There are three ways to run this project. Pick the one that fits your setup.

### Option 1: Localhost (same machine)

Run server and client on your desktop. No networking needed.

**`.env` settings:**
```env
HOST=127.0.0.1
PORT=7860
SERVER_WS_URL=ws://127.0.0.1:7860
```

**Run:**
```bash
# Terminal 1 — start the server
uv run python server.py

# Terminal 2 — start the client
uv run python client.py
```

### Option 2: Remote VPS with Tailscale (or direct IP)

Run server on a VPS, connect from your desktop over a Tailscale VPN (or public IP). Traffic is plain WebSocket — on Tailscale it's encrypted by WireGuard automatically. **Warning:** Using a direct public IP without Tailscale or a VPN sends microphone audio unencrypted over the internet. Prefer Option 3 (WSS) for public deployments without Tailscale.

**Server `.env`:**
```env
HOST=0.0.0.0
PORT=7860
```

**Client `.env`:**
```env
SERVER_WS_URL=ws://<tailscale-ip-or-public-ip>:7860
```

**Run server on VPS:**
```bash
uv run python server.py
```

**Run client on desktop:**
```bash
uv run python client.py
```

> Make sure port 7860/TCP is open in the server's firewall.

### Option 3: Remote VPS with Domain (Secure WSS)

Run server on a VPS and use a domain with SSL. The server itself is plain WS — place **Caddy** (or Nginx) in front to terminate TLS.

**Caddy config** (`/etc/caddy/Caddyfile`):
```caddy
hermes.your-domain.com {
    reverse_proxy localhost:7860
}
```

**Server `.env`:**
```env
HOST=127.0.0.1
PORT=7860
```

**Client `.env`:**
```env
SERVER_WS_URL=wss://hermes.your-domain.com
```

**Run:**
```bash
# On VPS — start server (Caddy proxies WSS -> WS)
uv run python server.py

# On desktop — client connects securely via WSS
uv run python client.py
```

```bash
sudo caddy reload
```

## Firewall Reference

| Port | Protocol | Purpose |
|------|----------|---------|
| 7860 | TCP | WebSocket audio stream (keep private behind firewall/Caddy) |
| 443  | TCP | HTTPS / WSS (public, for Caddy reverse proxy) |
| 80   | TCP | HTTP / ACME challenge (public, for Let's Encrypt cert renewal) |

## About Hermes Agent

Hermes Agent is an open-source autonomous AI agent by [Nous Research](https://nousresearch.com/). Key features:
- Persistent memory across sessions
- Self-improving skills (GEPA closed learning loop)
- Multi-platform gateway (Telegram, Discord, CLI, etc.)
- 40+ built-in tools
- MIT licensed, fully self-hostable

Learn more at [hermes-agent.nousresearch.com](https://hermes-agent.nousresearch.com/).
