from app.tools.extract_voice_information import (
    extract_voice_information,
)


def run_test(name, transcript, language="en"):
    print(f"\nTEST: {name}")

    result = extract_voice_information(
        transcript=transcript,
        language=language,
    )

    for key, value in result.items():
        print(f"{key}: {value}")

    return result


# Test 1: Measurements and equipment ID
result1 = run_test(
    "MEASUREMENTS AND EQUIPMENT",
    "Transformer DT-114 voltage is 440 volts "
    "and temperature is 45 degrees Celsius.",
)

assert result1["status"] == "success"
assert result1["requires_worker_confirmation"] is True
assert len(result1["measurements"]) >= 1
assert len(result1["equipment_ids"]) >= 1


# Test 2: Hindi-English mixed speech
result2 = run_test(
    "HINGLISH TRANSCRIPT",
    "Transformer ka voltage 440 hai aur temperature 45 degree hai.",
    language="hi",
)

assert result2["status"] == "success"
assert result2["requires_worker_confirmation"] is True


# Test 3: Normal observation
result3 = run_test(
    "NORMAL OBSERVATION",
    "The work area has been prepared.",
)

assert result3["status"] == "success"
assert result3["requires_worker_confirmation"] is False


# Test 4: Empty transcript
result4 = run_test(
    "EMPTY TRANSCRIPT",
    "",
)

assert result4["status"] == "failed"
assert result4["requires_worker_confirmation"] is True


print("\nALL VOICE INFORMATION TESTS PASSED")