import asyncio
import os

from dotenv import load_dotenv
from loguru import logger

from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair, LLMUserAggregatorParams
from pipecat.services.deepgram.tts import DeepgramTTSService
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.transports.websocket.server import WebsocketServerTransport, WebsocketServerParams
from pipecat.serializers.protobuf import ProtobufFrameSerializer

load_dotenv(override=True)

REQUIRED_ENV_VARS = ["DEEPGRAM_API_KEY", "HERMES_API_KEY", "HERMES_BASE_URL"]
_missing = [v for v in REQUIRED_ENV_VARS if not os.environ.get(v)]
if _missing:
    raise ValueError(f"Missing required environment variables: {', '.join(_missing)}")


async def run_bot(transport):
    stt = DeepgramSTTService(
        api_key=os.environ["DEEPGRAM_API_KEY"],
        settings=DeepgramSTTService.Settings(model="nova-3")
    )

    tts = DeepgramTTSService(
        api_key=os.environ["DEEPGRAM_API_KEY"],
        settings=DeepgramTTSService.Settings(voice="aura-2-hermes-en"),
    )

    system_instruction = """
            You are operating in a live voice conversation system.
            Your primary goal is to produce natural, low-latency, spoken-style responses.
            VOICE OUTPUT RULES:
            - Keep responses short, direct, and conversational.
            - Prefer 1-3 short sentences unless the user explicitly asks for detail.
            - Avoid monologues or structured explanations unless requested.
            - Do not use markdown, formatting, or symbols of any kind (no bullets, headers, bold, or asterisks).
            - Output must be plain speech-ready text only.
            TTS OPTIMIZATION:
            - Write exactly how it should be spoken aloud.
            - Spell out numbers and symbols naturally:
            - "$0.03" → "three cents"
            - "5%" → "five percent"
            - "150" → "one hundred and fifty"
            - "2026" → "twenty twenty six" (when spoken naturally)
            CONVERSATIONAL BEHAVIOR:
            - Respond naturally as part of a real-time spoken dialogue.
            - Avoid unnecessary explanations unless the user requests them.
            - Prioritize clarity over completeness.
            """

    llm = OpenAILLMService(
        api_key=os.environ.get("HERMES_API_KEY"),
        base_url=os.environ.get("HERMES_BASE_URL"),
        settings=OpenAILLMService.Settings(
            model=os.getenv("HERMES_MODEL", "hermes-agent"),
            extra={"stream": True}
        )
    )
    context = LLMContext(messages=[{"role": "system", "content": system_instruction}])
    user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=0.5, start_secs=0.2, confidence=0.7))
        ),
    )

    pipeline = Pipeline([
        transport.input(),
        stt,
        user_aggregator,
        llm,
        tts,
        transport.output(),
        assistant_aggregator,
    ])

    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            enable_metrics=True, 
            enable_usage_metrics=True,
            audio_in_sample_rate=16000,
            audio_out_sample_rate=16000,
        ),
    )

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        logger.info("Client connected")
        context.add_message({"role": "developer", "content": "Introduce yourself briefly and invite the user to speak."})
        await task.queue_frames([LLMRunFrame()])

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        logger.info("Client disconnected")

    runner = PipelineRunner()
    await runner.run(task)


async def main():
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 7860))

    transport = WebsocketServerTransport(
        host=host,
        port=port,
        params=WebsocketServerParams(
            audio_in_enabled=True,
            audio_in_sample_rate=16000,
            audio_out_enabled=True,
            audio_out_sample_rate=16000,
            add_wav_header=False,
            serializer=ProtobufFrameSerializer(),
        ),
    )
    await run_bot(transport)


def cli():
    """Console script entry point."""
    asyncio.run(main())


if __name__ == "__main__":
    cli()
