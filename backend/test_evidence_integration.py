
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

from app.db.session import SessionLocal
from app.services.evidence import (
    upload_evidence,
    retrieve_evidence,
    retrieve_task_evidence,
)

WORKER_ID = UUID("2b95f325-9c2f-4ed9-9482-fc054c7c4c39")
ASSIGNMENT_ID = UUID("288e9de9-fc54-4b3b-8f6a-db4eab5e7b11")
INSTANCE_ID = UUID("4c4d9449-39d8-45ec-8470-a0b3cf1bd2a1")

db = SessionLocal()
storage_path = None

try:
    print("\nTEST 1: UPLOAD EVIDENCE")

    with open("sample_evidence.txt", "rb") as f:
        upload = UploadFile(
            filename="sample_evidence.txt",
            file=f,
            headers={"content-type": "text/plain"},
        )

        result = upload_evidence(
            db=db,
            worker_id=WORKER_ID,
            assignment_id=ASSIGNMENT_ID,
            task_instance_id=INSTANCE_ID,
            file=upload,
            evidence_type="document",
        )

    print("Upload result:", result)

    evidence_id = UUID(result["evidence_id"])

    print("\nTEST 2: RETRIEVE EVIDENCE")

    evidence = retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=WORKER_ID,
    )

    print("Evidence ID:", evidence.id)
    print("Filename:", evidence.original_filename)
    print("Processing status:", evidence.processing_status)

    storage_path = evidence.storage_path

    print("\nTEST 3: VERIFY ORIGINAL FILE")

    print("File exists:", Path(storage_path).exists())

    print("\nTEST 4: RETRIEVE TASK EVIDENCE")

    records = retrieve_task_evidence(
        db=db,
        worker_id=WORKER_ID,
        assignment_id=ASSIGNMENT_ID,
    )

    print("Evidence records for task:", len(records))

    print("\nALL INTEGRATION TESTS COMPLETED")

finally:
    db.close()
