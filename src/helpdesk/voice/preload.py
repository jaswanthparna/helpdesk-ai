"""Download the local speech models before first use."""

from src.helpdesk.voice.synthesis import get_voice
from src.helpdesk.voice.transcription import (
    get_whisper_model,
)


if __name__ == "__main__":

    get_whisper_model()

    get_voice()

    print("Speech models are ready.")
