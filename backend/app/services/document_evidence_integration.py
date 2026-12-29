
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.evidence import update_evidence
from app.services.evidence import retrieve_evidence
from app.services.evidence_storage import EVIDENCE_DIR

from app.services.document_evidence import (
    analyze_uploaded_document,
)


def process_document_evidence(
    db: Session,
    evidence_id: UUID,
    worker_id: UUID,
    task_context: str = "",
) -> dict:
    """
    Process uploaded PDF/TXT evidence.

    Pipeline:
        Document validation and text extraction
        -> Scanned-page OCR
        -> Gemini field extraction
        -> Save results in Evidence database record.
    """

    # STEP 1: Retrieve evidence belonging to this worker.

    evidence = retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=worker_id,
    )

    # STEP 2: Verify evidence type.

    if evidence.evidence_type != "document":
        return {
            "status": "failed",
            "error": "This evidence is not a document.",
        }

    if evidence.processing_status == "processing":
        return {
            "status": "failed",
            "error": "This evidence is already being processed.",
        }

    # STEP 3: Validate stored file path.

    document_path = Path(evidence.storage_path).resolve()

    try:
        document_path.relative_to(EVIDENCE_DIR.resolve())
    except ValueError:
        return {
            "status": "failed",
            "error": "Invalid evidence storage path.",
        }

    if not document_path.is_file():
        return {
            "status": "failed",
            "error": "Stored document could not be found.",
        }

    # STEP 4: Mark evidence as processing.

    update_evidence(
        db=db,
        evidence=evidence,
        updates={
            "processing_status": "processing",
        },
    )

    db.commit()

    try:
        # STEP 5: Process document, OCR and extract fields.

        analysis_result = analyze_uploaded_document(
            document_path=str(document_path),
            task_context=task_context,
        )

        # STEP 6: Prepare database information.

        extracted_information = {
            "document_analysis": analysis_result,
        }

        document_info = analysis_result.get(
            "document", {}
        )

        ocr_result = analysis_result.get(
            "ocr", {}
        )

        extraction_result = analysis_result.get(
            "extraction"
        )

        quality_flags = {
            "document_type": document_info.get(
                "document_type"
            ),
            "page_count": document_info.get(
                "page_count"
            ),
            "text_pages": document_info.get(
                "text_pages"
            ),
            "scanned_pages": document_info.get(
                "scanned_pages"
            ),
            "document_truncated": document_info.get(
                "truncated", False
            ),
            "ocr_status": ocr_result.get("status"),
            "ocr_warnings": ocr_result.get(
                "warnings", []
            ),
            "extraction_status": (
                extraction_result.get("status")
                if isinstance(extraction_result, dict)
                else None
            ),
            "document_warnings": analysis_result.get(
                "warnings", []
            ),
        }

        # STEP 7: Determine processing status.

        ocr_is_valid = (
        isinstance(ocr_result, dict)
        and ocr_result.get("status") == "success"
        )

        extraction_is_valid = (
            isinstance(extraction_result, dict)
            and extraction_result.get("status") in {
                "success",
                "uncertain",
            }
        )

        if (
        analysis_result.get("status") in {"success", "uncertain"}
        and ocr_is_valid
        and extraction_is_valid
        ):
            processing_status = "processed"
        else:
            processing_status = "failed"

        # STEP 8: Save everything in Evidence.

        update_evidence(
            db=db,
            evidence=evidence,
            updates={
                "processing_status": processing_status,
                "extracted_information": extracted_information,
                "quality_flags": quality_flags,
            },
        )

        db.commit()
        db.refresh(evidence)

        return {
            "status": processing_status,
            "evidence_id": str(evidence.id),
            "processing_status": evidence.processing_status,
            "extracted_information": extracted_information,
            "quality_flags": quality_flags,
        }

    except Exception:
        db.rollback()

        # Re-fetch evidence after rollback.

        evidence = retrieve_evidence(
            db=db,
            evidence_id=evidence_id,
            worker_id=worker_id,
        )

        update_evidence(
            db=db,
            evidence=evidence,
            updates={
                "processing_status": "failed",
                "quality_flags": {
                    "processing_error": (
                        "An unexpected error occurred "
                        "during document evidence processing."
                    )
                },
            },
        )

        db.commit()

        raise
