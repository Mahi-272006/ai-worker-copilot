
from pathlib import Path

import whisper


# Load the model once, rather than reloading it for every audio file.
_model = None


def get_whisper_model():
    global _model

    if _model is None:
        _model = whisper.load_model("small")

    return _model


def transcribe_audio(audio_path: str) -> dict:
    """
    Convert worker audio into text.

    Supports multilingual speech, including Hindi, English,
    and Hindi-English code-mixing.

    The original audio file is never modified.
    """

    path = Path(audio_path)

    if not path.exists():
        return {
            "status": "failed",
            "error": "Audio file not found.",
            "transcript": None,
            "language": None,
        }

    if not path.is_file():
        return {
            "status": "failed",
            "error": "Invalid audio file path.",
            "transcript": None,
            "language": None,
        }

    detected_language = None

    try:
        model = get_whisper_model()

        result = model.transcribe(
            str(path),
            task="transcribe",
            language=None,
            temperature=0,
            condition_on_previous_text=False,
            fp16=False,
            verbose=False,
        )

        transcript = result.get("text", "").strip()
        detected_language = result.get("language")

        if not transcript:
            return {
                "status": "failed",
                "error": "No speech could be recognized.",
                "transcript": None,
                "language": detected_language,
                "segments": result.get("segments", []),
            }

        return {
            "status": "success",
            "transcript": transcript,
            "language": detected_language,
            "segments": result.get("segments", []),
        }

    except Exception as exc:
        return {
            "status": "failed",
            "error": f"Transcription failed: {str(exc)}",
            "transcript": None,
            "language": detected_language,
        }
