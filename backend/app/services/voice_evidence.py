
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.repositories.evidence import update_evidence
from app.services.evidence import retrieve_evidence
from app.services.evidence_storage import EVIDENCE_DIR

from app.tools.check_audio_quality import check_audio_quality
from app.tools.transcribe_audio import transcribe_audio
from app.tools.assess_transcription_confidence import (
    assess_transcription_confidence,
)
from app.tools.extract_voice_information import (
    extract_voice_information,
)
from app.tools.confirm_voice_information import (
    confirm_voice_information,
)


def process_voice_evidence(
    db: Session,
    evidence_id: UUID,
    worker_id: UUID,
) -> dict:
    """
    Process an uploaded audio evidence file.

    Pipeline:
        Audio quality
        -> Whisper transcription
        -> Confidence assessment
        -> Gemini information extraction
        -> Worker confirmation

    Results are saved against the existing Evidence record.
    """

    # 1. Retrieve evidence belonging to this worker.
    evidence = retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=worker_id,
    )

    # 2. Only audio evidence can use this pipeline.
    if evidence.evidence_type != "audio":
        return {
            "status": "failed",
            "error": "This evidence is not an audio file.",
        }

    if evidence.processing_status == "processing":
        return {
            "status": "failed",
            "error": "This evidence is already being processed.",
        }

    # 3. Validate the stored file path.
    audio_path = Path(evidence.storage_path).resolve()

    try:
        audio_path.relative_to(EVIDENCE_DIR.resolve())
    except ValueError:
        return {
            "status": "failed",
            "error": "Invalid evidence storage path.",
        }

    if not audio_path.is_file():
        return {
            "status": "failed",
            "error": "Stored audio file could not be found.",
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
        # STEP 1: AUDIO QUALITY
        # -----------------------------------------

        audio_result = check_audio_quality(
            str(audio_path)
        )

        # Stop if the recording cannot be used.
        if (
            audio_result.get("status") != "success"
            or not audio_result.get("usable", False)
        ):
            confirmation_result = confirm_voice_information(
                confidence_result={},
                extraction_result={},
                audio_quality_result=audio_result,
            )

            extracted_information = {
                "transcript": None,
                "language": None,
                "measurements": [],
                "equipment_ids": [],
                "safety_instructions": [],
                "other_observations": [],
                "uncertainty_notes": [],
                "transcription_confidence": None,
                "confirmation": confirmation_result,
            }

            update_evidence(
                db=db,
                evidence=evidence,
                updates={
                    "processing_status": "processed",
                    "extracted_information": extracted_information,
                    "quality_flags": {
                        "audio_quality": audio_result,
                    },
                },
            )

            db.commit()

            return {
                "status": "processed",
                "evidence_id": str(evidence.id),
                "processing_status": "processed",
                "extracted_information": extracted_information,
                "quality_flags": {
                    "audio_quality": audio_result,
                },
            }

        # -----------------------------------------
        # STEP 2: WHISPER TRANSCRIPTION
        # -----------------------------------------

        transcription_result = transcribe_audio(
            str(audio_path)
        )

        # -----------------------------------------
        # STEP 3: CONFIDENCE ASSESSMENT
        # -----------------------------------------

        confidence_result = assess_transcription_confidence(
            transcription_result
        )

        extraction_result = {
            "status": "failed",
            "error": "Transcription was unsuccessful.",
            "requires_worker_confirmation": True,
        }

        # -----------------------------------------
        # STEP 4: GEMINI INFORMATION EXTRACTION
        # -----------------------------------------

        if transcription_result.get("status") == "success":

            extraction_result = extract_voice_information(
                transcript=transcription_result["transcript"],
                language=transcription_result.get("language"),
            )

        # -----------------------------------------
        # STEP 5: WORKER CONFIRMATION
        # -----------------------------------------

        confirmation_result = confirm_voice_information(
            confidence_result=confidence_result,
            extraction_result=extraction_result,
            audio_quality_result=audio_result,
        )

        # -----------------------------------------
        # STEP 6: PREPARE DATABASE RESULTS
        # -----------------------------------------

        if extraction_result.get("status") == "success":

            measurements = extraction_result.get(
                "measurements", []
            )

            equipment_ids = extraction_result.get(
                "equipment_ids", []
            )

            safety_instructions = extraction_result.get(
                "safety_instructions", []
            )

            other_observations = extraction_result.get(
                "other_observations", []
            )

            uncertainty_notes = extraction_result.get(
                "uncertainty_notes", []
            )

        else:
            measurements = []
            equipment_ids = []
            safety_instructions = []
            other_observations = []
            uncertainty_notes = []

        extracted_information = {
            "transcript": transcription_result.get("transcript"),
            "language": transcription_result.get("language"),
            "measurements": measurements,
            "equipment_ids": equipment_ids,
            "safety_instructions": safety_instructions,
            "other_observations": other_observations,
            "uncertainty_notes": uncertainty_notes,
            "transcription_confidence": confidence_result,
            "extraction_status": extraction_result.get("status"),
            "extraction_error": extraction_result.get("error"),
            "confirmation": confirmation_result,
        }

        quality_flags = {
            "audio_quality": audio_result,
            "audio_warnings": audio_result.get("warnings", []),
            "transcription_warnings": confidence_result.get(
                "warnings", []
            ),
            "transcription_assessment": confidence_result.get(
                "assessment"
            ),
        }

        # -----------------------------------------
        # STEP 7: SAVE RESULTS
        # -----------------------------------------

        update_evidence(
            db=db,
            evidence=evidence,
            updates={
                "processing_status": "processed",
                "extracted_information": extracted_information,
                "quality_flags": quality_flags,
            },
        )

        db.commit()
        db.refresh(evidence)

        return {
            "status": "processed",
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
                        "during voice evidence processing."
                    )
                },
            },
        )

        db.commit()

        raise
