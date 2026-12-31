UNSAFE_INDICATORS = (
    "exposed wire",
    "live wire",
    "electric shock",
    "electrical shock",
    "smoke detected",
    "fire detected",
    "gas leak",
    "oil leak",
    "chemical spill",
    "without helmet",
    "without gloves",
    "without safety shoes",
    "without safety equipment",
    "missing ppe",
    "injured",
    "injury",
    "unsafe condition",
    "emergency",
)


def validate_safety(extracted_information: dict | None) -> dict:
    checks = []
    issues = []

    if not extracted_information:
        return {
            "checks_passed": checks,
            "issues": issues,
        }

    def collect_text(value):
        texts = []

        if isinstance(value, dict):
            for item in value.values():
                texts.extend(collect_text(item))

        elif isinstance(value, list):
            for item in value:
                texts.extend(collect_text(item))

        elif isinstance(value, str):
            texts.append(value)

        return texts

    text_content = " ".join(
        collect_text(extracted_information)
    ).lower()

    for indicator in UNSAFE_INDICATORS:
        if indicator in text_content:
            issues.append({
                "field": "safety_observation",
                "issue": f"Potential safety concern detected: {indicator}.",
                "severity": "critical",
            })

    if not issues:
        checks.append("no_known_unsafe_indicators_detected")

    return {
        "checks_passed": checks,
        "issues": issues,
    }