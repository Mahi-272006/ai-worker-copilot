
from app.tools.assess_transcription_confidence import (
    assess_transcription_confidence,
)


def run_test(name, result):
    print(f"\nTEST: {name}")

    assessment = assess_transcription_confidence(result)

    for key, value in assessment.items():
        print(f"{key}: {value}")

    return assessment


# Test 1: Good transcription with a critical voltage reading.
good_result = {
    "status": "success",
    "transcript": "I need to check the transformer voltage. Voltage reading 440 volts.",
    "language": "en",
    "segments": [
        {
            "text": "I need to check the transformer voltage. Voltage reading 440 volts.",
            "avg_logprob": -0.25,
            "no_speech_prob": 0.01,
            "compression_ratio": 1.2,
        }
    ],
}

result1 = run_test("GOOD TRANSCRIPTION WITH VOLTAGE", good_result)

assert result1["status"] == "success"
assert result1["assessment"] == "review_required"
assert result1["requires_worker_confirmation"] is True


# Test 2: Uncertain transcription.
uncertain_result = {
    "status": "success",
    "transcript": "The voltage reading is 440 volts.",
    "language": "en",
    "segments": [
        {
            "text": "The voltage reading is 440 volts.",
            "avg_logprob": -1.5,
            "no_speech_prob": 0.1,
            "compression_ratio": 1.3,
        }
    ],
}

result2 = run_test("UNCERTAIN TRANSCRIPTION", uncertain_result)

assert result2["assessment"] == "low_reliability"
assert result2["requires_worker_confirmation"] is True


# Test 3: No critical information and no obvious issues.
normal_result = {
    "status": "success",
    "transcript": "Please prepare the work area.",
    "language": "en",
    "segments": [
        {
            "text": "Please prepare the work area.",
            "avg_logprob": -0.2,
            "no_speech_prob": 0.01,
            "compression_ratio": 1.1,
        }
    ],
}

result3 = run_test("NORMAL TRANSCRIPTION", normal_result)

assert result3["assessment"] == "no_obvious_issues"
assert result3["requires_worker_confirmation"] is False


print("\nALL TRANSCRIPTION CONFIDENCE TESTS PASSED")
