import asyncio
import os
import time
from collections import deque
from enum import Enum, auto

import numpy as np
import pyaudio
import websockets
from dotenv import load_dotenv
from loguru import logger

from pipecat.serializers.protobuf import ProtobufFrameSerializer
from pipecat.frames.frames import ErrorFrame, InputAudioRawFrame, OutputAudioRawFrame, InputTransportMessageFrame

from hermes_voice.wakeword_detector import WakeWordConfig, WakeWordDetector

load_dotenv()

logger.disable("pipecat.serializers")

WS_URL = os.getenv("SERVER_WS_URL", "ws://127.0.0.1:7860")
AUDIO_FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000
CHUNK = 960

VOICE_ENERGY_THRESHOLD = 100.0


class ClientState(Enum):
    DORMANT = auto()
    CONNECTING = auto()


async def run_client():
    ww_config = WakeWordConfig(
        model_path=os.getenv("WAKEWORD_MODEL_PATH") or None,
        model_name=os.getenv("WAKEWORD_MODEL_NAME", "jarvis"),
        threshold=float(os.getenv("WAKEWORD_THRESHOLD", "0.5")),
        debounce=float(os.getenv("WAKEWORD_DEBOUNCE", "2.0")),
    )
    silence_timeout = float(os.getenv("SILENCE_TIMEOUT_SECONDS", "30"))

    ww_detector = None
    try:
        ww_detector = WakeWordDetector(ww_config)
    except Exception as exc:
        logger.warning(f"Wake word detection unavailable ({exc}), falling back to always-connected mode")

    p = pyaudio.PyAudio()
    mic_stream = None
    speaker_stream = None

    try:
        mic_stream = p.open(
            format=AUDIO_FORMAT, channels=CHANNELS, rate=RATE,
            input=True, frames_per_buffer=CHUNK,
        )
        speaker_stream = p.open(
            format=AUDIO_FORMAT, channels=CHANNELS, rate=RATE,
            output=True, frames_per_buffer=CHUNK,
        )

        serializer = ProtobufFrameSerializer()

        buffer_seconds = 2.0
        buffer = deque(maxlen=int(buffer_seconds * RATE / CHUNK))

        state = ClientState.DORMANT if ww_detector else ClientState.CONNECTING

        while True:
            if state == ClientState.DORMANT:
                state = await _dormant_loop(mic_stream, buffer, ww_detector, ww_config)

            elif state == ClientState.CONNECTING:
                state = await _streaming_session(WS_URL, mic_stream, speaker_stream, serializer, silence_timeout, buffer)

    finally:
        if mic_stream:
            mic_stream.stop_stream()
            mic_stream.close()
        if speaker_stream:
            speaker_stream.stop_stream()
            speaker_stream.close()
        p.terminate()
        logger.info("Audio streams closed")


async def _dormant_loop(mic_stream, buffer, ww_detector, ww_config):
    logger.info("DORMANT — listening for wake word ...")
    last_detection_time = 0.0
    while True:
        data = await asyncio.to_thread(mic_stream.read, CHUNK, exception_on_overflow=False)
        frame = np.frombuffer(data, dtype=np.int16)
        buffer.append(frame)

        if len(buffer) < buffer.maxlen:
            continue

        now = time.monotonic()
        if now - last_detection_time < ww_config.debounce:
            continue

        chunk = np.concatenate(list(buffer))
        scores = ww_detector.predict(chunk)
        if scores and max(scores.values()) >= ww_config.threshold:
            detected_name = max(scores, key=scores.get)
            logger.info(f"Wake word '{detected_name}' detected ({scores[detected_name]:.2f})")
            last_detection_time = now
            return ClientState.CONNECTING


async def _streaming_session(ws_url, mic_stream, speaker_stream, serializer, silence_timeout, buffer):
    logger.info(f"CONNECTING to {ws_url} ...")
    try:
        async with websockets.connect(ws_url) as ws:
            logger.info("STREAMING — audio streaming (silence timeout: {:.0f}s)", silence_timeout)
            return await _listening_phase(ws, mic_stream, speaker_stream, serializer, silence_timeout, buffer)
    except (websockets.exceptions.ConnectionClosed, OSError) as exc:
        logger.error(f"Connection failed: {exc}")
        await asyncio.sleep(2)
        return ClientState.DORMANT
    except Exception as exc:
        logger.error(f"Unexpected error ({type(exc).__name__}): {exc}")
        await asyncio.sleep(2)
        return ClientState.DORMANT


async def _listening_phase(ws, mic_stream, speaker_stream, serializer, silence_timeout, buffer):
    last_audio_time = time.monotonic()
    frames_sent = 0
    frames_received = 0
    start_time = time.monotonic()
    done = asyncio.Event()

    async def send_audio():
        nonlocal last_audio_time, frames_sent
        try:
            while not done.is_set():
                data = await asyncio.to_thread(mic_stream.read, CHUNK, exception_on_overflow=False)
                audio_np = np.frombuffer(data, dtype=np.int16).astype(np.float32)
                energy = np.sqrt(np.mean(audio_np ** 2))
                if energy > VOICE_ENERGY_THRESHOLD:
                    last_audio_time = time.monotonic()

                frame = OutputAudioRawFrame(audio=data, sample_rate=RATE, num_channels=CHANNELS)
                payload = await serializer.serialize(frame)
                if payload:
                    await ws.send(payload)
                    frames_sent += 1
                    if frames_sent % 100 == 0:
                        elapsed = time.monotonic() - start_time
                        logger.info(f"Mic  | {frames_sent} chunks sent ({elapsed:.1f}s)")
                await asyncio.sleep(0)
        except websockets.exceptions.ConnectionClosed:
            done.set()

    async def receive_audio():
        nonlocal frames_received
        try:
            async for message in ws:
                frame = await serializer.deserialize(message)
                if isinstance(frame, InputAudioRawFrame):
                    await asyncio.to_thread(speaker_stream.write, frame.audio)
                    frames_received += 1
                    if frames_received % 100 == 0:
                        logger.debug(f"Speaker | {frames_received} audio chunks received")
                elif isinstance(frame, ErrorFrame):
                    logger.error(f"Server error: {frame.message}")
                elif isinstance(frame, InputTransportMessageFrame):
                    msg_type = frame.message.get('type')
                    data = frame.message.get('data', {})

                    if msg_type == 'user-transcription':
                        if data.get('final'):
                            logger.info(f"User said: {data.get('text')}")
                    elif msg_type == 'bot-tts-text':
                        logger.info(f"Bot saying: {data.get('text')}")
                    elif msg_type == 'metrics':
                        ttfb = data.get('ttfb')
                        processing = data.get('processing')
                        if ttfb:
                            for t in ttfb:
                                logger.debug(f"TTFB ({t.get('processor')}): {t.get('value'):.3f}s")
                        if processing:
                            for p in processing:
                                logger.debug(f"Processing ({p.get('processor')}): {p.get('value'):.3f}s")
                    elif msg_type in ('user-started-speaking', 'user-stopped-speaking'):
                        logger.debug(f"User: {msg_type.replace('user-', '')}")
                    elif msg_type in ('bot-started-speaking', 'bot-stopped-speaking'):
                        logger.debug(f"Bot: {msg_type.replace('bot-', '')}")
                elif frame is not None:
                    logger.trace(f"Received unknown frame type: {type(frame)}")
        except websockets.exceptions.ConnectionClosed:
            done.set()

    async def silence_monitor():
        while not done.is_set():
            if time.monotonic() - last_audio_time > silence_timeout:
                logger.info(f"Silence timeout ({silence_timeout}s), going dormant")
                done.set()
                try:
                    await ws.close()
                except Exception:
                    pass
                return
            await asyncio.sleep(0.5)

    tasks = [
        asyncio.create_task(send_audio()),
        asyncio.create_task(receive_audio()),
        asyncio.create_task(silence_monitor()),
    ]
    await asyncio.gather(*tasks, return_exceptions=True)
    for t in tasks:
        t.cancel()

    buffer.clear()
    return ClientState.DORMANT


if __name__ == "__main__":
    asyncio.run(run_client())
