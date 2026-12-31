import hashlib
import json
import math


def extraction_fingerprint(information: dict | None, confidence: float | None,
                           quality_flags: dict | None) -> str:
    """Identify the exact data shown for validation and confirmation."""
    payload = json.dumps([information, confidence, quality_flags], sort_keys=True,
                         separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def assess_technical_quality(flags: dict | None) -> str:
    """Return usable, warning, failed or unknown. Metadata alone is not a warning."""
    if not flags:
        return "unknown"
    image = flags.get("image_quality")
    audio = flags.get("audio_quality")
    if isinstance(image, dict):
        if image.get("status") != "success" or image.get("usable") is not True:
            return "failed"
        if (image.get("quality_flags") or image.get("warnings")
                or flags.get("image_warnings")
                or flags.get("image_suitability") != "suitable"
                or flags.get("component_match") != "match"):
            return "warning"
        return "usable"
    if isinstance(audio, dict):
        if audio.get("status") != "success" or audio.get("usable") is not True:
            return "failed"
        if (audio.get("warnings") or flags.get("audio_warnings")
                or flags.get("transcription_warnings")
                or flags.get("transcription_assessment") != "no_obvious_issues"):
            return "warning"
        return "usable"
    if "ocr_status" in flags or "extraction_status" in flags:
        if flags.get("ocr_status") != "success" or flags.get("extraction_status") != "success":
            return "failed"
        if (flags.get("document_truncated") or flags.get("ocr_warnings")
                or flags.get("document_warnings") or flags.get("missing_fields")):
            return "warning"
        return "usable"
    # Unknown metadata cannot establish technical usability.
    return "warning"


def assess_evidence_confidence(confidence: float | None, quality_flags: dict | None,
                               *, worker_confirmed_unknown: bool = False) -> dict:
    """Confidence is an extraction-only score in [0, 1], or None when unavailable.

    Technical indicators are never converted into an extraction score. An explicit
    confirmation may resolve only the missing-score question for the same snapshot.
    """
    checks = []
    issues = []
    confirmation = False
    review = False

    if confidence is None:
        if worker_confirmed_unknown:
            checks.append("unknown_extraction_confidence_worker_confirmed")
        else:
            issues.append({"field": "confidence", "issue": "Evidence confidence score is unavailable.",
                           "severity": "medium"})
            confirmation = True
    elif (isinstance(confidence, bool) or not isinstance(confidence, (float, int))
          or not math.isfinite(confidence) or not 0 <= confidence <= 1):
        issues.append({"field": "confidence", "issue": "Confidence score is outside the valid 0–1 range.",
                       "severity": "high"})
        review = True
    elif confidence < 0.80:
        level = "low" if confidence < 0.60 else "moderate"
        issues.append({"field": "confidence", "issue": f"Evidence confidence is {level}.",
                       "severity": "high" if level == "low" else "medium"})
        confirmation = True
    else:
        checks.append("evidence_confidence_sufficient")

    quality = assess_technical_quality(quality_flags)
    if quality == "unknown":
        issues.append({"field": "quality_flags", "issue": "Technical quality is unavailable.",
                       "severity": "high"})
        confirmation = True
    elif quality in {"failed", "warning"}:
        issues.append({"field": "quality_flags", "issue": "Evidence contains quality warnings or failures.",
                       "severity": "high", "details": quality_flags})
        confirmation = True
    elif quality == "usable":
        checks.append("technical_quality_usable")

    return {"checks_passed": checks, "issues": issues,
            "requires_worker_confirmation": confirmation, "requires_supervisor_review": review}
