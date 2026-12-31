
import re


# Whisper diagnostic thresholds.
# These are provisional heuristics, not calibrated confidence probabilities.
LOW_LOGPROB_THRESHOLD = -1.0
HIGH_NO_SPEECH_THRESHOLD = 0.6
HIGH_COMPRESSION_RATIO = 2.4

# Critical information should be confirmed by the worker.
CRITICAL_PATTERNS = [
    r"\b\d+(?:\.\d+)?\s*(?:volts?|v|kv|kilovolts?)\b",
    r"\b\d+(?:\.\d+)?\s*(?:amps?|amperes?|a|ma)\b",
    r"\b\d+(?:\.\d+)?\s*(?:watts?|kw|kilowatts?)\b",
    r"\b\d+(?:\.\d+)?\s*(?:mm|cm|m|meters?|metres|kg|grams?|°c|celsius)\b",
    r"\b(?:dt|transformer|equipment|machine)[-\s]?\d+\b",
]

# Words that may indicate safety-critical instructions.
SAFETY_KEYWORDS = [
    "switch off",
    "switch on",
    "disconnect",
    "connect",
    "isolate",
    "energize",
    "de-energize",
    "shutdown",
    "shut down",
    "high voltage",
    "live wire",
    "electric shock",
    "grounding",
    "earthing",
    "short circuit",
    "fire",
    "emergency",
    "danger",
    "सुरक्षा",
    "बंद करो",
    "चालू करो",
    "बिजली",
    "खतरा",
]

MEASUREMENT_TERMS = re.compile(
    r"\b(?:voltage|volts?|current|temperature|pressure|resistance|frequency|reading)\b"
    r"|वोल्टेज|वोल्ट|करंट|तापमान|दबाव",
    re.IGNORECASE,
)


def identify_critical_information(transcript: str) -> dict:
    """
    Identify measurements, equipment IDs and safety-related phrases.

    Detection is rule-based and may not recognize every expression.
    """

    text = transcript.lower()

    measurements = []

    for pattern in CRITICAL_PATTERNS:
        matches = re.findall(pattern, text, flags=re.IGNORECASE)
        measurements.extend(matches)

    safety_terms = [
        keyword
        for keyword in SAFETY_KEYWORDS
        if keyword in text
    ]
    measurement_terms = list(dict.fromkeys(MEASUREMENT_TERMS.findall(text)))

    return {
        "measurements_and_equipment_ids": list(set(measurements)),
        "safety_related_terms": safety_terms,
        "measurement_terms": measurement_terms,
        "requires_confirmation": bool(measurements or safety_terms or measurement_terms),
    }


def assess_transcription_confidence(transcription_result: dict) -> dict:
    """
    Assess Whisper transcription reliability using segment diagnostics.

    This function does not verify whether the transcript is factually correct.
    Critical information is flagged for worker confirmation.
    """

    if not isinstance(transcription_result, dict):
        return {
            "status": "failed",
            "error": "Invalid transcription result.",
        }

    if transcription_result.get("status") != "success":
        return {
            "status": "failed",
            "error": "A successful transcription is required.",
        }

    transcript = transcription_result.get("transcript")

    if not isinstance(transcript, str) or not transcript.strip():
        return {
            "status": "failed",
            "error": "Transcript is empty or invalid.",
        }

    segments = transcription_result.get("segments", [])

    if not isinstance(segments, list) or not segments:
        return {
            "status": "needs_review",
            "transcript": transcript,
            "language": transcription_result.get("language"),
            "assessment": "unavailable",
            "warnings": ["No segment diagnostics are available."],
            "uncertain_segments": [],
            "critical_information": identify_critical_information(transcript),
            "requires_worker_confirmation": True,
        }

    uncertain_segments = []
    warnings = []

    valid_diagnostics = 0

    for index, segment in enumerate(segments):

        if not isinstance(segment, dict):
            warnings.append(
                f"Segment {index} has an invalid format."
            )
            continue

        text = str(segment.get("text", "")).strip()

        avg_logprob = segment.get("avg_logprob")
        no_speech_prob = segment.get("no_speech_prob")
        compression_ratio = segment.get("compression_ratio")

        segment_warnings = []
        diagnostics_before = valid_diagnostics

        if avg_logprob is not None:
            try:
                avg_logprob = float(avg_logprob)

                if not -100 <= avg_logprob <= 0:
                    raise ValueError

                if avg_logprob < LOW_LOGPROB_THRESHOLD:
                    segment_warnings.append(
                        "Low average log probability."
                    )

                valid_diagnostics += 1

            except (TypeError, ValueError):
                warnings.append(
                    f"Segment {index} has invalid avg_logprob."
                )

        if no_speech_prob is not None:
            try:
                no_speech_prob = float(no_speech_prob)

                if not 0 <= no_speech_prob <= 1:
                    raise ValueError

                if no_speech_prob > HIGH_NO_SPEECH_THRESHOLD:
                    segment_warnings.append(
                        "High probability of no speech."
                    )

                valid_diagnostics += 1

            except (TypeError, ValueError):
                warnings.append(
                    f"Segment {index} has invalid no_speech_prob."
                )

        if compression_ratio is not None:
            try:
                compression_ratio = float(compression_ratio)

                if compression_ratio < 0:
                    raise ValueError

                if compression_ratio > HIGH_COMPRESSION_RATIO:
                    segment_warnings.append(
                        "Unusually high compression ratio."
                    )

                valid_diagnostics += 1

            except (TypeError, ValueError):
                warnings.append(
                    f"Segment {index} has invalid compression_ratio."
                )

        if valid_diagnostics == diagnostics_before:
            warnings.append(f"Segment {index} has no valid diagnostics.")

        if segment_warnings:
            uncertain_segments.append({
                "segment_index": index,
                "text": text,
                "warnings": segment_warnings,
            })

    critical_information = identify_critical_information(transcript)

    if not valid_diagnostics:
        warnings.append(
            "No valid Whisper diagnostic metrics were available."
        )

    if uncertain_segments:
        warnings.append(
            "Some transcript segments may be unreliable."
        )

    diagnostics_have_warnings = bool(warnings)
    if critical_information["requires_confirmation"]:
        warnings.append(
            "Critical information detected. Worker confirmation is required."
        )

    requires_confirmation = (
        bool(warnings)
        or bool(uncertain_segments)
        or critical_information["requires_confirmation"]
        or not valid_diagnostics
    )

    if not valid_diagnostics:
        assessment = "unavailable"
    elif uncertain_segments or diagnostics_have_warnings:
        assessment = "low_reliability"
    elif critical_information["requires_confirmation"]:
        assessment = "review_required"
    else:
        assessment = "no_obvious_issues"

    return {
        "status": "success",
        "transcript": transcript,
        "language": transcription_result.get("language"),
        "assessment": assessment,
        "diagnostics_available": valid_diagnostics > 0,
        "uncertain_segments": uncertain_segments,
        "critical_information": critical_information,
        "requires_worker_confirmation": requires_confirmation,
        "warnings": warnings,
    }
