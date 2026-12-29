
def confirm_voice_information(
    confidence_result: dict,
    extraction_result: dict,
    audio_quality_result: dict | None = None,
) -> dict:
    """
    Combine voice-processing results and create one
    worker confirmation question when needed.

    This function does not contact the worker itself.
    It returns a message for the API/frontend to display.
    """

    # 1. Check whether the recording was usable.
    if audio_quality_result is not None:

        if (
            audio_quality_result.get("status") != "success"
            or not audio_quality_result.get("usable", False)
        ):
            return {
                "status": "needs_new_recording",
                "requires_worker_confirmation": True,
                "question": (
                    "I could not clearly hear your recording. "
                    "Please record your message again in a quieter "
                    "place and speak clearly."
                ),
                "confirmation_items": [],
            }

    # 2. If transcription confidence assessment failed,
    # do not silently trust the transcript.
    if (
        not isinstance(confidence_result, dict)
        or confidence_result.get("status") != "success"
    ):
        return {
            "status": "needs_review",
            "requires_worker_confirmation": True,
            "question": (
                "I could not reliably check your voice recording. "
                "Please repeat your message."
            ),
            "confirmation_items": [],
        }

    # 3. If Gemini extraction failed, ask the worker to repeat.
    if (
        not isinstance(extraction_result, dict)
        or extraction_result.get("status") != "success"
    ):
        return {
            "status": "needs_review",
            "requires_worker_confirmation": True,
            "question": (
                "I could not understand your reported information "
                "reliably. Please repeat your message."
            ),
            "confirmation_items": [],
        }

    # 4. Combine the confirmation requirements.
    confidence_needs_confirmation = (
        confidence_result.get("requires_worker_confirmation", False)
    )

    extraction_needs_confirmation = (
        extraction_result.get("requires_worker_confirmation", False)
    )

    requires_confirmation = (
        confidence_needs_confirmation
        or extraction_needs_confirmation
    )

    # 5. No confirmation needed.
    if not requires_confirmation:
        return {
            "status": "no_confirmation_needed",
            "requires_worker_confirmation": False,
            "question": None,
            "confirmation_items": [],
        }

    # 6. Collect important extracted information.
    confirmation_items = []

    for measurement in extraction_result.get("measurements", []):
        value = measurement.get("value", "")
        unit = measurement.get("unit", "")
        measurement_type = measurement.get("type", "measurement")

        reported_value = f"{value} {unit}".strip()

        confirmation_items.append(
            f"{measurement_type}: {reported_value}"
        )

    for equipment_id in extraction_result.get("equipment_ids", []):
        confirmation_items.append(
            f"Equipment ID: {equipment_id}"
        )

    for instruction in extraction_result.get("safety_instructions", []):
        confirmation_items.append(
            f"Safety information: {instruction}"
        )

    for note in extraction_result.get("uncertainty_notes", []):
        confirmation_items.append(
            f"Unclear information: {note}"
        )

    # 7. Build ONE question, not multiple separate questions.
    transcript = extraction_result.get("transcript", "").strip()

    if confirmation_items:
        details = "\n".join(
            f"- {item}" for item in confirmation_items
        )

        question = (
            "I heard and extracted the following information:\n"
            f"{details}\n\n"
            "Is this correct? Please confirm or tell me what "
            "needs to be corrected."
        )

    elif confidence_needs_confirmation:
        question = (
            "Some parts of your voice recording may not have been "
            "transcribed reliably.\n\n"
            f"I heard: \"{transcript}\"\n\n"
            "Is this what you said? Please confirm or repeat "
            "the unclear part."
        )

    else:
        question = (
            "Please confirm that the information you reported "
            "is correct."
        )

    return {
        "status": "confirmation_required",
        "requires_worker_confirmation": True,
        "question": question,
        "confirmation_items": confirmation_items,
        "transcript": transcript,
        "confidence_assessment": confidence_result.get("assessment"),
    }
