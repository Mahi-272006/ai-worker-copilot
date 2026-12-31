import re


MEASUREMENT_KEYWORDS = (
    "voltage",
    "current",
    "temperature",
    "pressure",
    "weight",
    "length",
    "height",
    "diameter",
    "distance",
    "speed",
    "frequency",
    "resistance",
    "measurement",
)

NUMBER_PATTERN = re.compile(r"-?\d+(?:\.\d+)?")


def validate_measurements(extracted_information: dict | None) -> dict:
    checks = []
    issues = []

    if not extracted_information:
        return {
            "checks_passed": checks,
            "issues": issues,
        }

    def inspect(value, path=""):
        if isinstance(value, dict):
            for key, item in value.items():
                # Pixel dimensions describe the file, not equipment readings.
                if not path and key == "image_metadata":
                    continue
                inspect(item, f"{path}.{key}" if path else str(key))

        elif isinstance(value, list):
            for index, item in enumerate(value):
                inspect(item, f"{path}[{index}]")

        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            key = path.lower()

            if any(word in key for word in MEASUREMENT_KEYWORDS):
                issues.append({
                    "field": path,
                    "issue": (
                        "A numeric measurement was extracted. "
                        "Its unit and expected range must be verified."
                    ),
                    "severity": "medium",
                })

        elif isinstance(value, str):
            key = path.lower()

            if any(word in key for word in MEASUREMENT_KEYWORDS):
                if NUMBER_PATTERN.search(value) and not re.search(
                    r"\b(v|kv|a|ma|°c|celsius|bar|psi|kg|g|mm|cm|m|hz|ohm|Ω)\b",
                    value.lower(),
                ):
                    issues.append({
                        "field": path,
                        "issue": "Measurement unit could not be identified.",
                        "severity": "high",
                    })

    inspect(extracted_information)

    if not issues:
        checks.append("no_measurement_unit_issues_detected")

    return {
        "checks_passed": checks,
        "issues": issues,
    }
