
import sys
from pprint import pprint

from app.tools.check_audio_quality import check_audio_quality
from app.tools.transcribe_audio import transcribe_audio
from app.tools.assess_transcription_confidence import (
    assess_transcription_confidence,
)
from app.tools.extract_voice_information import (
    extract_voice_information,
)
from app.tools.confirm_voice_information import (
    confirm_voice_information,
)


def run_voice_pipeline(audio_path: str):

    print("\n========== STEP 1: AUDIO QUALITY ==========")

    audio_result = check_audio_quality(audio_path)
    pprint(audio_result)

    if (
        audio_result.get("status") != "success"
        or not audio_result.get("usable", False)
    ):
        print("\nRecording cannot be processed reliably.")
        return

    print("\n========== STEP 2: WHISPER TRANSCRIPTION ==========")

    transcription_result = transcribe_audio(audio_path)
    pprint(transcription_result)

    if transcription_result.get("status") != "success":
        print("\nTranscription failed.")
        return

    transcript = transcription_result["transcript"]
    language = transcription_result.get("language")

    print("\n========== STEP 3: CONFIDENCE ASSESSMENT ==========")

    confidence_result = assess_transcription_confidence(
        transcription_result
    )
    pprint(confidence_result)

    print("\n========== STEP 4: GEMINI EXTRACTION ==========")

    extraction_result = extract_voice_information(
        transcript=transcript,
        language=language,
    )
    pprint(extraction_result)

    print("\n========== STEP 5: WORKER CONFIRMATION ==========")

    confirmation_result = confirm_voice_information(
        confidence_result=confidence_result,
        extraction_result=extraction_result,
        audio_quality_result=audio_result,
    )

    pprint(confirmation_result)

    print("\n========== PIPELINE RESULT ==========")

    print("Status:", confirmation_result["status"])
    print(
        "Worker confirmation required:",
        confirmation_result["requires_worker_confirmation"],
    )

    if confirmation_result.get("question"):
        print("\nMessage for worker:")
        print(confirmation_result["question"])


if __name__ == "__main__":

    if len(sys.argv) < 2:
        print(
            "Usage: python test_voice_pipeline.py <audio_file_path>"
        )
        sys.exit(1)

    run_voice_pipeline(sys.argv[1])
