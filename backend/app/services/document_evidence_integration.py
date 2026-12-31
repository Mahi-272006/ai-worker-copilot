from uuid import UUID

from sqlalchemy.orm import Session

from app.services.document_evidence import analyze_uploaded_document
from app.services.evidence_processing import run_processing
from app.services.evidence_storage import EVIDENCE_DIR


def process_document_evidence(db: Session, evidence_id: UUID, worker_id: UUID,
                              task_context: str = "", *, recover_abandoned: bool = False) -> dict:
    def extract(path):
        analysis = analyze_uploaded_document(document_path=str(path), task_context=task_context)
        document = analysis.get("document") or {}
        ocr = analysis.get("ocr") or {}
        extraction = analysis.get("extraction") or {}
        valid = (analysis.get("status") in {"success", "uncertain"}
                 and ocr.get("status") == "success" and extraction.get("status") in {"success", "uncertain"})
        return {
            "processing_status": "processed" if valid else "failed",
            "extracted_information": {"document_analysis": analysis},
            "quality_flags": {
                "document_type": document.get("document_type"), "page_count": document.get("page_count"),
                "text_pages": document.get("text_pages"), "scanned_pages": document.get("scanned_pages"),
                "document_truncated": document.get("truncated", False), "ocr_status": ocr.get("status"),
                "ocr_warnings": ocr.get("warnings", []), "extraction_status": extraction.get("status"),
                "document_warnings": [*analysis.get("warnings", []), *extraction.get("warnings", [])],
                "missing_fields": extraction.get("missing_fields", []),
            },
        }

    return run_processing(db, evidence_id, worker_id, EVIDENCE_DIR, extract, recover_abandoned=recover_abandoned)
