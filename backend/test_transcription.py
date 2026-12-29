
from app.tools.transcribe_audio import transcribe_audio

AUDIO_PATH = "test_audio.m4a"

print("TEST: AUDIO TRANSCRIPTION")

result = transcribe_audio(AUDIO_PATH)

print("\nResult:")
print("Status:", result["status"])
print("Transcript:", result.get("transcript"))
print("Detected language:", result.get("language"))

if result["status"] == "success":
    print("Segments:", len(result.get("segments", [])))
    print("\nTRANSCRIPTION TEST PASSED")
else:
    print("TRANSCRIPTION TEST FAILED")
    print("Error:", result.get("error"))
