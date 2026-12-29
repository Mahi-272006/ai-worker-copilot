
import sys
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

from app.db.session import SessionLocal
from app.services.evidence import (
    upload_evidence,
    retrieve_evidence,
)
from app.services.voice_evidence import process_voice_evidence


WORKER_ID = UUID("2b95f325-9c2f-4ed9-9482-fc054c7c4c39")
ASSIGNMENT_ID = UUID("288e9de9-fc54-4b3b-8f6a-db4eab5e7b11")
INSTANCE_ID = UUID("4c4d9449-39d8-45ec-8470-a0b3cf1bd2a1")


if len(sys.argv) < 2:
    print("Usage: python test_voice_evidence_integration.py <audio_file>")
    sys.exit(1)


audio_file = Path(sys.argv[1])

if not audio_file.is_file():
    print(f"Audio file not found: {audio_file}")
    sys.exit(1)


db = SessionLocal()

try:
    # STEP 1: UPLOAD AUDIO
    print("\nTEST 1: UPLOAD AUDIO EVIDENCE")

    with audio_file.open("rb") as f:
        upload = UploadFile(
            filename=audio_file.name,
            file=f,
            headers={"content-type": "audio/wav"},
        )

        upload_result = upload_evidence(
            db=db,
            worker_id=WORKER_ID,
            assignment_id=ASSIGNMENT_ID,
            task_instance_id=INSTANCE_ID,
            file=upload,
            evidence_type="audio",
        )

    print("Upload result:", upload_result)

    evidence_id = UUID(upload_result["evidence_id"])

    # STEP 2: PROCESS THE SAVED AUDIO
    print("\nTEST 2: PROCESS VOICE EVIDENCE")

    processing_result = process_voice_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=WORKER_ID,
    )

    print("Processing status:", processing_result["status"])

    # STEP 3: RETRIEVE THE SAME DATABASE RECORD
    print("\nTEST 3: VERIFY DATABASE RECORD")

    evidence = retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=WORKER_ID,
    )

    print("Evidence ID:", evidence.id)
    print("Filename:", evidence.original_filename)
    print("Processing status:", evidence.processing_status)
    print("Original audio exists:", Path(evidence.storage_path).exists())

    # STEP 4: DISPLAY SAVED INFORMATION
    print("\nTEST 4: EXTRACTED INFORMATION")

    information = evidence.extracted_information or {}

    print("Transcript:", information.get("transcript"))
    print("Language:", information.get("language"))
    print("Measurements:", information.get("measurements"))
    print("Equipment IDs:", information.get("equipment_ids"))
    print("Safety instructions:", information.get("safety_instructions"))
    print("Other observations:", information.get("other_observations"))
    print("Uncertainty notes:", information.get("uncertainty_notes"))

    # STEP 5: DISPLAY CONFIRMATION QUESTION
    print("\nTEST 5: WORKER CONFIRMATION")

    confirmation = information.get("confirmation") or {}

    print("Confirmation status:", confirmation.get("status"))
    print(
        "Requires worker confirmation:",
        confirmation.get("requires_worker_confirmation"),
    )
    print("Question:", confirmation.get("question"))

    print("\nALL VOICE EVIDENCE INTEGRATION TESTS COMPLETED")

finally:
    db.close()
