def validate_requirements(
    extracted_information: dict | None,
    checklist_item: dict | None,
) -> dict:
    checks = []
    issues = []

    if not extracted_information:
        issues.append({
            "field": "extracted_information",
            "issue": "No usable information was extracted from the evidence.",
            "severity": "high",
        })
        return {"checks_passed": checks, "issues": issues}

    checks.append("extracted_information_available")

    if checklist_item:
        if checklist_item.get("instructions"):
            checks.append("checklist_instructions_available")
        else:
            issues.append({
                "field": "checklist_instructions",
                "issue": "Checklist instructions are unavailable.",
                "severity": "medium",
            })
    else:
        checks.append("evidence_not_linked_to_specific_checklist_item")

    return {
        "checks_passed": checks,
        "issues": issues,
    }