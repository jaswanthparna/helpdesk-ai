import io
import logging
import os
import re
import wave

from functools import lru_cache
from pathlib import Path
from threading import Lock


logger = logging.getLogger(__name__)

# Public domain voice from the LJ Speech dataset.
DEFAULT_VOICE = "en_US-ljspeech-medium"

MAX_SPOKEN_LENGTH = 1500

_inference_lock = Lock()


class SynthesisError(RuntimeError):
    """Raised when speech synthesis cannot be completed."""


def spoken_text(
    answer: str,
) -> str:
    """
    Prepare an answer for listening: identifiers that are
    only useful on screen are removed.
    """

    # Citations such as [HR-LEAVE:v1:c4]

    text = re.sub(
        r"\s*\[[A-Z][A-Z0-9-]*:v\d+:c\d+\]",
        "",
        answer,
    )

    # Ticket identifiers

    text = re.sub(
        r"\s*\|?\s*(?:ID:\s*)?"
        r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r"\[REDACTED_([A-Z_]+)\]",
        lambda match: (
            "redacted "
            + match.group(1).lower().replace("_", " ")
        ),
        text,
    )

    lines = [
        line.strip(" -*|").strip()
        for line in text.splitlines()
    ]

    text = " ".join(
        line
        if line.endswith((".", "!", "?", ":", ","))
        else f"{line}."
        for line in lines
        if line
    )

    if len(text) <= MAX_SPOKEN_LENGTH:

        return text

    # Stop at the end of a sentence.

    shortened = text[:MAX_SPOKEN_LENGTH]

    end = shortened.rfind(". ")

    if end > 0:

        shortened = shortened[: end + 1]

    return (
        f"{shortened} "
        "The full answer is shown on screen."
    )


def voice_directory() -> Path:

    return Path(
        os.getenv(
            "PIPER_VOICE_DIR",
            str(Path.home() / ".cache" / "piper-voices"),
        )
    )


@lru_cache(maxsize=1)
def get_voice():

    from piper_tts import PiperVoice
    from piper_tts.download_voices import download_voice

    directory = voice_directory()

    model_path = directory / f"{DEFAULT_VOICE}.onnx"

    config_path = directory / f"{DEFAULT_VOICE}.onnx.json"

    if not (
        model_path.exists() and config_path.exists()
    ):

        # Only the voice model is downloaded, once.
        # Employee text never leaves this computer.

        directory.mkdir(parents=True, exist_ok=True)

        download_voice(DEFAULT_VOICE, directory)

    return PiperVoice.load(
        model_path,
        config_path=config_path,
    )


def synthesize_answer(
    answer: str,
) -> bytes:
    """
    Return WAV audio for an answer.

    Synthesis is local, so employee records and policy
    answers are handled the same way.
    """

    text = spoken_text(answer)

    if not text:

        raise SynthesisError(
            "There is no text to speak."
        )

    try:

        output = io.BytesIO()

        with _inference_lock:

            with wave.open(output, "wb") as audio:

                get_voice().synthesize_wav(text, audio)

        return output.getvalue()

    except Exception as exc:

        logger.warning(
            "Speech synthesis failed: error_type=%s",
            type(exc).__name__,
        )

        raise SynthesisError(
            "Speech synthesis is temporarily unavailable."
        ) from exc
