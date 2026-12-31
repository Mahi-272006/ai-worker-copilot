from uuid import UUID

from sqlalchemy.orm import Session

from app.services.evidence_processing import run_processing
from app.services.evidence_storage import EVIDENCE_DIR
from app.tools.check_audio_quality import check_audio_quality
from app.tools.transcribe_audio import transcribe_audio
from app.tools.assess_transcription_confidence import assess_transcription_confidence
from app.tools.extract_voice_information import extract_voice_information
from app.tools.confirm_voice_information import confirm_voice_information


def process_voice_evidence(db: Session, evidence_id: UUID, worker_id: UUID,
                           *, recover_abandoned: bool = False) -> dict:
    def extract(path):
        audio = check_audio_quality(str(path))
        if audio.get("status") != "success" or not audio.get("usable", False):
            confirmation = confirm_voice_information(confidence_result={}, extraction_result={}, audio_quality_result=audio)
            return {
                "processing_status": "failed",
                "extracted_information": {
                    "transcript": None, "language": None, "measurements": [], "equipment_ids": [],
                    "safety_instructions": [], "other_observations": [], "uncertainty_notes": [],
                    "transcription_confidence": None, "confirmation": confirmation,
                },
                "quality_flags": {"audio_quality": audio},
            }
        transcription = transcribe_audio(str(path))
        confidence = assess_transcription_confidence(transcription)
        extraction = {"status": "failed", "requires_worker_confirmation": True}
        if transcription.get("status") == "success":
            extraction = extract_voice_information(transcript=transcription["transcript"],
                                                   language=transcription.get("language"))
        confirmation = confirm_voice_information(confidence_result=confidence, extraction_result=extraction,
                                                 audio_quality_result=audio)
        valid = extraction.get("status") == "success"
        information = {
            "transcript": transcription.get("transcript"), "language": transcription.get("language"),
            **{key: extraction.get(key, []) if valid else [] for key in
               ("measurements", "equipment_ids", "safety_instructions", "other_observations", "uncertainty_notes")},
            "transcription_confidence": confidence, "extraction_status": extraction.get("status"),
            "extraction_error": None if valid else "Voice information extraction failed.",
            "confirmation": confirmation,
        }
        return {
            "processing_status": "processed" if transcription.get("status") == "success" and valid else "failed",
            "extracted_information": information,
            "quality_flags": {"audio_quality": audio, "audio_warnings": audio.get("warnings", []),
                              "transcription_warnings": confidence.get("warnings", []),
                              "transcription_assessment": confidence.get("assessment")},
        }

    return run_processing(db, evidence_id, worker_id, EVIDENCE_DIR, extract, recover_abandoned=recover_abandoned)
