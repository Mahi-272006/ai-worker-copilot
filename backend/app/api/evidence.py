
from uuid import UUID
from typing import Literal
from app.agents.multimodal_evidence import MultimodalEvidenceAgent
from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session
from app.tools.task_details import get_task_details
from fastapi import HTTPException
from app.db.session import get_db
from app.services.evidence import (
    upload_evidence,
    retrieve_evidence,
    retrieve_task_evidence,
)

from app.services.validation import validate_evidence
from app.services.evidence_processing import processing_eligibility

from app.schemas.evidence import EvidenceValidationResponse
from app.schemas.evidence import (
    EvidenceOut,
    EvidenceUploadResponse,
    EvidenceProcessingResponse,
    EvidenceListResponse,
    EvidenceProcessingEligibility,
)


router = APIRouter(prefix="/evidence", tags=["Evidence"])


@router.post("/upload", response_model=EvidenceUploadResponse)
def upload_evidence_endpoint(
    worker_id: UUID = Form(...),
    assignment_id: UUID = Form(...),
    task_instance_id: UUID = Form(...),
    evidence_type: Literal["audio", "image", "document"] = Form(...),
    checklist_item_id: UUID = Form(...),
    replaces_evidence_id: UUID | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    return upload_evidence(
        db=db,
        worker_id=worker_id,
        assignment_id=assignment_id,
        task_instance_id=task_instance_id,
        file=file,
        evidence_type=evidence_type,
        checklist_item_id=checklist_item_id,
        replaces_evidence_id=replaces_evidence_id,
    )



@router.post("/{evidence_id}/process", response_model=EvidenceProcessingResponse)
def process_evidence_endpoint(
    evidence_id: UUID,
    worker_id: UUID = Form(...),
    recover_abandoned: bool = Form(False),
    db: Session = Depends(get_db),
):
    # 1. Retrieve the uploaded evidence.
    evidence = retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=worker_id,
    )
    if evidence.evidence_type == "image" and not evidence.checklist_item_id:
        raise HTTPException(
        status_code=400,
        detail="Image evidence must be linked to a checklist item.",
    )



    # 2. Retrieve the corresponding task details.
    task = get_task_details(
        db=db,
        worker_id=worker_id,
        assignment_id=evidence.assignment_id,
    )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Assigned task not found.",
        )

    # 3. Find the checklist item linked to this evidence.
    checklist_item = None

    if evidence.checklist_item_id:
        checklist_item = next(
            (
                item
                for item in task["checklist"]
                if item["id"] == evidence.checklist_item_id
            ),
            None,
        )

    if evidence.checklist_item_id and checklist_item is None:
        raise HTTPException(
            status_code=400,
            detail="Evidence checklist item does not belong to this task.",
        )

    # 4. Build trusted task context.
    task_context = (
        f"Task: {task['title']}\n"
        f"Description: {task['description']}\n"
    )

    expected_component = None

    if checklist_item:
        task_context += (
            f"Checklist item: {checklist_item['title']}\n"
            f"Instructions: {checklist_item['instructions']}\n"
        )

        expected_component = checklist_item["title"]

    # 5. Process evidence using the multimodal agent.
    agent = MultimodalEvidenceAgent(db)

    result = agent.process(
        evidence_id=evidence_id,
        worker_id=worker_id,
        expected_component=expected_component,
        task_context=task_context,
        recover_abandoned=recover_abandoned,
    )

    # 6. Retrieve updated evidence.
    updated_evidence = retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=worker_id,
    )
    
    return {
        "evidence_id": evidence_id,
        "evidence_type": updated_evidence.evidence_type,
        "processing_status": updated_evidence.processing_status,
        "result": result,
    }

@router.get("/{evidence_id}/processing-eligibility", response_model=EvidenceProcessingEligibility)
def processing_eligibility_endpoint(evidence_id: UUID, worker_id: UUID, db: Session = Depends(get_db)):
    return processing_eligibility(db, evidence_id, worker_id)


@router.get("/{evidence_id}", response_model=EvidenceOut)
def get_evidence_endpoint(
    evidence_id: UUID,
    worker_id: UUID,
    db: Session = Depends(get_db),
):
    return retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=worker_id,
    )


@router.get("/task/{assignment_id}", response_model=EvidenceListResponse)
def get_task_evidence_endpoint(
    assignment_id: UUID,
    worker_id: UUID,
    db: Session = Depends(get_db),
):
    evidence_records = retrieve_task_evidence(
        db=db,
        worker_id=worker_id,
        assignment_id=assignment_id,
    )

    return {"evidence": evidence_records}


@router.post(
    "/{evidence_id}/validate",
    response_model=EvidenceValidationResponse,
)
def validate_evidence_endpoint(
    evidence_id: UUID,
    worker_id: UUID = Form(...),
    db: Session = Depends(get_db),
):
    return validate_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=worker_id,
    )
