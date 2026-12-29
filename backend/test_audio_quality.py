
from app.tools.check_audio_quality import check_audio_quality

AUDIO_PATH = "transformer voltage noisy.wav"  # Replace with your actual audio filename.

print("\nTEST: AUDIO QUALITY CHECK")

result = check_audio_quality(AUDIO_PATH)

print("\nResult:")
for key, value in result.items():
    print(f"{key}: {value}")
