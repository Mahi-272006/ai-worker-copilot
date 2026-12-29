
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.evidence import update_evidence
from app.services.evidence import retrieve_evidence
from app.services.evidence_storage import EVIDENCE_DIR

from app.services.image_evidence import analyze_uploaded_image


def process_image_evidence(
    db: Session,
    evidence_id: UUID,
    worker_id: UUID,
    expected_component: str,
    task_context: str = "",
) -> dict:
    """
    Process an uploaded image evidence file.

    Pipeline:
        Image validation and normalization
        -> Technical image quality checks
        -> Gemini visual assessment
        -> Save results in Evidence database record.
    """

    # 1. Retrieve evidence belonging to this worker.
    evidence = retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=worker_id,
    )

    # 2. Only image evidence can use this pipeline.
    if evidence.evidence_type != "image":
        return {
            "status": "failed",
            "error": "This evidence is not an image file.",
        }

    if evidence.processing_status == "processing":
        return {
            "status": "failed",
            "error": "This evidence is already being processed.",
        }

    # 3. Validate the stored file path.
    image_path = Path(evidence.storage_path).resolve()

    try:
        image_path.relative_to(EVIDENCE_DIR.resolve())
    except ValueError:
        return {
            "status": "failed",
            "error": "Invalid evidence storage path.",
        }

    if not image_path.is_file():
        return {
            "status": "failed",
            "error": "Stored image file could not be found.",
        }

    # 4. Mark the record as processing.
    update_evidence(
        db=db,
        evidence=evidence,
        updates={"processing_status": "processing"},
    )
    db.commit()

    try:
        # -----------------------------------------
        # STEP 1: IMAGE ANALYSIS
        # -----------------------------------------

        analysis_result = analyze_uploaded_image(
            image_path=str(image_path),
            expected_component=expected_component,
            task_context=task_context,
        )

        # -----------------------------------------
        # STEP 2: PREPARE DATABASE RESULTS
        # -----------------------------------------

        visual_analysis = analysis_result.get(
            "visual_analysis"
        )

        quality_result = analysis_result.get("quality")

        # Keep the complete analysis, including rejection
        # reasons, rather than storing only accepted observations.
        extracted_information = {
            "image_metadata": analysis_result.get(
                "image_metadata"
            ),
            "visual_analysis": visual_analysis,
        }

        quality_flags = {
            "image_quality": quality_result,
            "image_warnings": (
                quality_result.get("warnings", [])
                if isinstance(quality_result, dict)
                else []
            ),
            "image_suitability": (
                visual_analysis.get("image_suitability")
                if isinstance(visual_analysis, dict)
                else None
            ),
            "component_match": (
                visual_analysis.get("component_match")
                if isinstance(visual_analysis, dict)
                else None
            ),
        }

        # -----------------------------------------
        # STEP 3: SAVE RESULTS
        # -----------------------------------------

        quality_is_valid = (
    isinstance(quality_result, dict)
    and quality_result.get("status") == "success"
)

        if (
        quality_is_valid
        and analysis_result.get("status") in {
        "success",
        "needs_retake",
        "uncertain",
        }
        ):
            processing_status = "processed"
        else:
            processing_status = "failed"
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

        # Re-fetch the record after rollback.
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
                        "during image evidence processing."
                    )
                },
            },
        )

        db.commit()

        raise
