import asyncio
import os
import time

import pyaudio
import websockets
from dotenv import load_dotenv
from loguru import logger

from pipecat.serializers.protobuf import ProtobufFrameSerializer
from pipecat.frames.frames import ErrorFrame, InputAudioRawFrame, OutputAudioRawFrame

load_dotenv()

WS_URL = os.getenv("SERVER_WS_URL", "ws://127.0.0.1:7860")
AUDIO_FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000
CHUNK = 960


async def run_client():
    p = pyaudio.PyAudio()
    mic_stream = None
    speaker_stream = None

    try:
        mic_stream = p.open(format=AUDIO_FORMAT, channels=CHANNELS, rate=RATE, input=True, frames_per_buffer=CHUNK)
        speaker_stream = p.open(format=AUDIO_FORMAT, channels=CHANNELS, rate=RATE, output=True, frames_per_buffer=CHUNK)

        serializer = ProtobufFrameSerializer()

        logger.info(f"Connecting to {WS_URL} ...")
        try:
            async with websockets.connect(WS_URL) as ws:
                logger.info("Connected | audio streaming (Ctrl+C to stop)")

                async def send_audio():
                    frames_sent = 0
                    t0 = time.monotonic()
                    while True:
                        data = await asyncio.to_thread(mic_stream.read, CHUNK, exception_on_overflow=False)
                        frame = OutputAudioRawFrame(audio=data, sample_rate=RATE, num_channels=CHANNELS)
                        payload = await serializer.serialize(frame)
                        if payload:
                            await ws.send(payload)
                            frames_sent += 1
                            if frames_sent % 100 == 0:
                                elapsed = time.monotonic() - t0
                                logger.info(f"Mic  | {frames_sent} chunks sent ({elapsed:.1f}s)")
                        await asyncio.sleep(0)

                async def receive_audio():
                    frames_received = 0
                    async for message in ws:
                        frame = await serializer.deserialize(message)
                        if isinstance(frame, InputAudioRawFrame):
                            await asyncio.to_thread(speaker_stream.write, frame.audio)
                            frames_received += 1
                            if frames_received % 20 == 0:
                                logger.debug(f"Speaker | {frames_received} chunks received")
                        elif isinstance(frame, ErrorFrame):
                            logger.error(f"Server error: {frame.message}")
                        elif frame is not None:
                            logger.debug(f"Frame received: {type(frame).__name__}")

                await asyncio.gather(send_audio(), receive_audio())

        except websockets.exceptions.ConnectionClosed:
            logger.info("Disconnected")
        except Exception as e:
            logger.error(f"Unexpected error ({type(e).__name__}): {e}")
    finally:
        if mic_stream:
            mic_stream.stop_stream()
            mic_stream.close()
        if speaker_stream:
            speaker_stream.stop_stream()
            speaker_stream.close()
        p.terminate()
        logger.info("Audio streams closed")


if __name__ == "__main__":
    asyncio.run(run_client())
