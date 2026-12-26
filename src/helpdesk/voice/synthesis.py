import asyncio
import logging

import edge_tts


logger = logging.getLogger(__name__)

DEFAULT_VOICE = "en-IN-NeerjaNeural"

MAX_TEXT_LENGTH = 4000
MAX_AUDIO_BYTES = 8 * 1024 * 1024
TTS_TIMEOUT_SECONDS = 15


class SynthesisError(RuntimeError):
    """Raised when speech synthesis cannot be completed."""


def can_synthesize(
    *,
    intent: str,
    status: str,
    tools_used: tuple[str, ...],
    consent: bool,
) -> bool:

    return (
        consent
        and intent == "policy"
        and status == "supported"
        and not tools_used
    )


async def _generate_audio(text: str) -> bytes:

    communicator = edge_tts.Communicate(
        text=text,
        voice=DEFAULT_VOICE,
        rate="+0%",
    )

    audio = bytearray()

    async for chunk in communicator.stream():

        if chunk["type"] == "audio":

            audio.extend(chunk["data"])

            if len(audio) > MAX_AUDIO_BYTES:

                raise SynthesisError(
                    "Generated audio exceeds the size limit."
                )

    if not audio:

        raise SynthesisError(
            "No speech audio was generated."
        )

    return bytes(audio)


async def _generate_with_timeout(
    text: str,
) -> bytes:

    return await asyncio.wait_for(
        _generate_audio(text),
        timeout=TTS_TIMEOUT_SECONDS,
    )


def synthesize_policy_answer(
    text: str,
    *,
    intent: str,
    status: str,
    tools_used: tuple[str, ...],
    consent: bool,
) -> bytes:

    if not can_synthesize(
        intent=intent,
        status=status,
        tools_used=tools_used,
        consent=consent,
    ):

        raise SynthesisError(
            "This response cannot be sent to speech synthesis."
        )

    text = text.strip()

    if not text or len(text) > MAX_TEXT_LENGTH:

        raise SynthesisError(
            "Invalid speech synthesis text."
        )

    try:

        return asyncio.run(
            _generate_with_timeout(text)
        )

    except Exception as exc:

        logger.warning(
            "Speech synthesis failed: error_type=%s",
            type(exc).__name__,
        )

        raise SynthesisError(
            "Speech synthesis is temporarily unavailable."
        ) from exc