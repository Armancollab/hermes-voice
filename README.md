# Hermes Voice

A fast and lightweight voice client for [Hermes Agent](https://hermes-agent.nousresearch.com/). Talks via Deepgram, runs on Pipecat.
The server builds the pipeline, and the client connects to play and record audio.

## You'll need
- Python 3.11+
- `uv` (or pip)
- PortAudio if you're on a Mac (`brew install portaudio`)
- A working Hermes Agent instance
- Deepgram API keys

## Setup
```bash
git clone https://github.com/Armancollab/pipecat-quickstart
cd pipecat-quickstart
uv sync --extra client  # Just `uv sync` if you only need the server
```
Copy `.env.example` to `.env` and fill it out.

## Running it
You can run both on your local machine, or put the server on a VPS.

For local runs:
```bash
# terminal 1
uv run python -m hermes_voice.server

# terminal 2
uv run python -m hermes_voice.client
```

If you're running the server remotely, **getting the connection right is crucial**. I highly recommend using Tailscale to link them securely. Just grab your Tailscale IP, drop it into the client's `.env` as `SERVER_WS_URL=ws://<tailscale-ip>:7860`, and make sure port `7860` is open on the server. If you don't use Tailscale, you'll want to put it behind Caddy with secure WSS.

## Wake Word
It comes with a wake word ("jarvis").
Until you say it, the client sits locally and doesn't send anything over the network. Once triggered, it streams until you stop talking.
Want to use a different one? Set `WAKEWORD_MODEL_PATH` in your `.env` to any ONNX wake word model you have. You can easily download plenty of them from the [home-assistant-wakewords-collection](https://github.com/fwartner/home-assistant-wakewords-collection) repo.
