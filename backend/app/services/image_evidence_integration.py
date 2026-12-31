from uuid import UUID

from sqlalchemy.orm import Session

from app.services.evidence_processing import run_processing
from app.services.evidence_storage import EVIDENCE_DIR
from app.services.image_evidence import analyze_uploaded_image


def process_image_evidence(db: Session, evidence_id: UUID, worker_id: UUID,
                           expected_component: str | None, task_context: str = "",
                           *, recover_abandoned: bool = False) -> dict:
    def extract(path):
        if not expected_component:
            return {"processing_status": "failed", "quality_flags": {
                "processing_error": "The expected component is unavailable."}}
        analysis = analyze_uploaded_image(image_path=str(path), expected_component=expected_component,
                                          task_context=task_context)
        visual = analysis.get("visual_analysis")
        quality = analysis.get("quality")
        valid = isinstance(quality, dict) and quality.get("status") == "success"
        status = "processed" if valid and analysis.get("status") in {"success", "uncertain"} else "failed"
        return {
            "processing_status": status,
            "extracted_information": {"image_metadata": analysis.get("image_metadata"), "visual_analysis": visual},
            "quality_flags": {
                "image_quality": quality, "image_warnings": quality.get("warnings", []) if isinstance(quality, dict) else [],
                "image_suitability": visual.get("image_suitability") if isinstance(visual, dict) else None,
                "component_match": visual.get("component_match") if isinstance(visual, dict) else None,
            },
        }

    return run_processing(db, evidence_id, worker_id, EVIDENCE_DIR, extract, recover_abandoned=recover_abandoned)
