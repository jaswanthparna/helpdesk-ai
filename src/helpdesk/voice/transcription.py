import io
import logging
import re
import wave

from dataclasses import dataclass
from functools import lru_cache
from threading import Lock
from time import perf_counter

from faster_whisper import WhisperModel


logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_AUDIO_SECONDS = 60
MAX_TRANSCRIPT_LENGTH = 2000

WHISPER_MODEL = "base.en"

_inference_lock = Lock()


class TranscriptionError(RuntimeError):
    """Raised when audio cannot be processed safely."""


@dataclass(frozen=True)
class TranscriptionResult:

    text: str
    language: str
    audio_seconds: float
    processing_seconds: float


def normalize_employee_ids(text: str) -> str:
    """Write spoken IDs such as "E 1 0 2" as E102."""

    return re.sub(
        r"\be[\s.-]*(\d)[\s.-]*(\d)[\s.-]*(\d)\b",
        r"E\1\2\3",
        text,
        flags=re.IGNORECASE,
    )


def validate_audio(audio_bytes: bytes) -> float:

    if not audio_bytes:
        raise TranscriptionError("Audio recording is empty.")

    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise TranscriptionError("Audio recording is too large.")

    try:

        with wave.open(
            io.BytesIO(audio_bytes),
            "rb",
        ) as audio:

            frames = audio.getnframes()
            sample_rate = audio.getframerate()
            channels = audio.getnchannels()
            sample_width = audio.getsampwidth()

            if sample_rate not in {
                8000,
                16000,
                22050,
                24000,
                44100,
                48000,
            }:
                raise TranscriptionError(
                    "Unsupported audio sample rate."
                )

            if channels not in {1, 2}:
                raise TranscriptionError(
                    "Unsupported audio channels."
                )

            if sample_width not in {1, 2, 3, 4}:
                raise TranscriptionError(
                    "Unsupported audio sample width."
                )

            duration = frames / sample_rate

            if duration <= 0:
                raise TranscriptionError(
                    "Audio recording is empty."
                )

            if duration > MAX_AUDIO_SECONDS:
                raise TranscriptionError(
                    "Audio recording exceeds 60 seconds."
                )

            expected_bytes = (
                frames * channels * sample_width
            )

            if len(audio.readframes(frames)) != expected_bytes:
                raise TranscriptionError(
                    "Incomplete audio recording."
                )

            return duration

    except (wave.Error, EOFError) as exc:

        raise TranscriptionError(
            "Invalid WAV audio recording."
        ) from exc


@lru_cache(maxsize=1)
def get_whisper_model() -> WhisperModel:

    return WhisperModel(
        WHISPER_MODEL,
        device="cpu",
        compute_type="int8",
        cpu_threads=2,
        num_workers=1,
    )


def transcribe_audio(
    audio_bytes: bytes,
) -> TranscriptionResult:

    started_at = perf_counter()

    duration = validate_audio(audio_bytes)

    try:

        with _inference_lock:

            model = get_whisper_model()

            segments, info = model.transcribe(
                io.BytesIO(audio_bytes),
                language="en",
                beam_size=1,
                vad_filter=True,
                condition_on_previous_text=False,
            )

            text = " ".join(
                segment.text.strip()
                for segment in segments
                if segment.text.strip()
            ).strip()

    except Exception as exc:

        logger.exception(
            "Transcription failed: error_type=%s",
            type(exc).__name__,
        )

        raise TranscriptionError(
            "Speech recognition is temporarily unavailable."
        ) from exc

    text = normalize_employee_ids(text)

    if not text:

        raise TranscriptionError(
            "No speech was detected."
        )

    if len(text) > MAX_TRANSCRIPT_LENGTH:

        raise TranscriptionError(
            "Transcription exceeds the allowed length."
        )

    return TranscriptionResult(
        text=text,
        language=info.language,
        audio_seconds=duration,
        processing_seconds=(
            perf_counter() - started_at
        ),
    )