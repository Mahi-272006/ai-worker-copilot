
import sys
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

from app.db.session import SessionLocal
from app.services.evidence import (
    upload_evidence,
    retrieve_evidence,
)
from app.services.image_evidence_integration import (
    process_image_evidence,
)


WORKER_ID = UUID("2b95f325-9c2f-4ed9-9482-fc054c7c4c39")
ASSIGNMENT_ID = UUID("288e9de9-fc54-4b3b-8f6a-db4eab5e7b11")
INSTANCE_ID = UUID("4c4d9449-39d8-45ec-8470-a0b3cf1bd2a1")


if len(sys.argv) < 2:
    print(
        "Usage: python test_image_evidence_integration.py "
        "<image_file>"
    )
    sys.exit(1)


image_file = Path(sys.argv[1])

if not image_file.is_file():
    print(f"Image file not found: {image_file}")
    sys.exit(1)


db = SessionLocal()

try:
    # STEP 1: UPLOAD IMAGE
    print("\nTEST 1: UPLOAD IMAGE EVIDENCE")

    with image_file.open("rb") as f:
        upload = UploadFile(
            filename=image_file.name,
            file=f,
            headers={"content-type": "image/jpeg"},
        )

        upload_result = upload_evidence(
            db=db,
            worker_id=WORKER_ID,
            assignment_id=ASSIGNMENT_ID,
            task_instance_id=INSTANCE_ID,
            file=upload,
            evidence_type="image",
        )

    print("Upload result:", upload_result)

    evidence_id = UUID(upload_result["evidence_id"])

    # STEP 2: PROCESS IMAGE
    print("\nTEST 2: PROCESS IMAGE EVIDENCE")

    processing_result = process_image_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=WORKER_ID,
        expected_component="electrical transformer",
        task_context="Distribution transformer inspection",
    )

    print("Processing status:", processing_result["status"])

    # STEP 3: RETRIEVE SAME DATABASE RECORD
    print("\nTEST 3: VERIFY DATABASE RECORD")

    evidence = retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=WORKER_ID,
    )

    print("Evidence ID:", evidence.id)
    print("Filename:", evidence.original_filename)
    print("Processing status:", evidence.processing_status)
    print("Original image exists:", Path(evidence.storage_path).exists())

    # STEP 4: DISPLAY IMAGE METADATA
    print("\nTEST 4: IMAGE METADATA")

    information = evidence.extracted_information or {}

    print("Image metadata:", information.get("image_metadata"))

    # STEP 5: DISPLAY VISUAL ANALYSIS
    print("\nTEST 5: GEMINI VISUAL ANALYSIS")

    visual_analysis = information.get("visual_analysis") or {}

    print("Image suitability:", visual_analysis.get("image_suitability"))
    print("Component match:", visual_analysis.get("component_match"))
    print("Extraction allowed:", visual_analysis.get("extraction_allowed"))
    print(
    "Visible observations:",
    visual_analysis.get("visible_observations"),
    )

    print(
    "Visible text:",
    visual_analysis.get("visible_text"),
    )

    print(
    "Photo issues:",
    visual_analysis.get("photo_issues"),
    )

    print(
    "Uncertainties:",
    visual_analysis.get("uncertainties"),
    )

    print(
    "Retake instructions:",
    visual_analysis.get("retake_instructions"),
    )
    # STEP 6: DISPLAY QUALITY FLAGS
    print("\nTEST 6: SAVED IMAGE QUALITY FLAGS")

    print("Quality flags:", evidence.quality_flags)

    print("\nIMAGE EVIDENCE INTEGRATION TEST COMPLETED")

finally:
    db.close()
