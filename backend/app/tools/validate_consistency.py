MEASUREMENT_KEYWORDS = (
    "measurement",
    "voltage",
    "current",
    "temperature",
    "pressure",
    "weight",
    "length",
    "height",
    "diameter",
    "resistance",
)


def validate_consistency(
    current_evidence: dict,
    related_evidence: list[dict],
) -> dict:
    checks = []
    issues = []

    current_info = current_evidence.get("extracted_information") or {}

    def flatten(data, prefix=""):
        result = {}

        if isinstance(data, dict):
            for key, value in data.items():
                path = f"{prefix}.{key}" if prefix else str(key)

                if isinstance(value, (dict, list)):
                    result.update(flatten(value, path))
                elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
                    result[path.lower()] = value
        elif isinstance(data, list):
            for index, value in enumerate(data):
                path = f"{prefix}[{index}]"
                if isinstance(value, (dict, list)):
                    result.update(flatten(value, path))
                elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
                    result[path.lower()] = value

        return result

    current_values = flatten(current_info)

    for other in related_evidence:
        if other.get("id") == current_evidence.get("id"):
            continue

        other_values = flatten(
            other.get("extracted_information") or {}
        )

        for field, current_value in current_values.items():
            if field not in other_values:
                continue

            if not any(word in field for word in MEASUREMENT_KEYWORDS):
                continue

            other_value = other_values[field]

            if str(current_value).strip().lower() != str(other_value).strip().lower():
                issues.append({
                    "field": field,
                    "issue": (
                        "Conflicting measurement values were found "
                        "in different evidence records."
                    ),
                    "severity": "high",
                    "other_evidence_id": str(other.get("id")),
                })

    if not issues:
        checks.append("no_measurement_conflicts_detected")

    return {
        "checks_passed": checks,
        "issues": issues,
    }
