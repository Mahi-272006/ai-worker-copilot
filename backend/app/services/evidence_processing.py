"""Claim and finalize synchronous evidence processing under the task lock."""
from datetime import timezone, timedelta
from contextlib import contextmanager
from hashlib import blake2b
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select, text

from app.services.evidence import lock_evidence_task, prepare_evidence_reprocessing, retrieve_evidence

# Includes the initial attempt. Local transcription has no hard duration bound.
MAX_PROCESSING_ATTEMPTS = 3
ABANDONED_AFTER = timedelta(hours=2)


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _server_now(db):
    # PostgreSQL now() is the transaction start, potentially before a lock wait.
    clock = func.clock_timestamp() if db.get_bind().dialect.name == "postgresql" else func.now()
    return _utc(db.scalar(select(clock)))


@contextmanager
def processing_liveness_lock(db, evidence_id):
    """Keep a PostgreSQL session lock during extraction, outside the task transaction."""
    if db.get_bind().dialect.name != "postgresql":
        # SQLite is used for isolated unit tests, not multi-process deployment.
        yield
        return
    key = _processing_lock_key(evidence_id)

    with db.get_bind().connect() as connection:
        try:
            acquired = connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": key})
            connection.commit()
        except Exception:
            connection.invalidate()
            raise
        if not acquired:
            raise HTTPException(409, "A processing attempt is still running for this evidence.")
        try:
            yield
        finally:
            try:
                released = connection.scalar(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
                connection.commit()
                if not released:
                    connection.invalidate()
            except Exception:
                # Never return a possibly locked session to the pool.
                connection.invalidate()


def safe_analysis(value):
    """Keep extracted content while replacing provider exception details."""
    if isinstance(value, dict):
        return {key: ("Processing step failed." if key.lower() in
                      {"error", "error_message", "exception", "processing_error"} and item
                      else safe_analysis(item)) for key, item in value.items()}
    if isinstance(value, list):
        return [safe_analysis(item) for item in value]
    return value


def claim_processing(db, evidence_id, worker_id, *, recover_abandoned=False):
    try:
        evidence = retrieve_evidence(db, evidence_id, worker_id)
        lock_evidence_task(db, evidence)
        check_processing_eligibility(db, evidence, recover_abandoned=recover_abandoned)
        now = _server_now(db)
        attempt_id = uuid4()
        evidence.processing_attempt_id = attempt_id
        evidence.processing_started_at = now
        evidence.processing_attempt_count += 1
        evidence.processing_status = "processing"
        storage_path = evidence.storage_path
        db.commit()
        return attempt_id, storage_path
    except Exception:
        db.rollback()
        raise


def check_processing_eligibility(db, evidence, *, recover_abandoned=False):
    """Shared policy. Claims enforce it under locks; UI checks are advisory only."""
    prepare_evidence_reprocessing(db, evidence)
    now = _server_now(db)
    status = evidence.processing_status
    if status == "processing":
        if not recover_abandoned:
            raise HTTPException(409, "Processing is already in progress. Explicit recovery is required.")
        if evidence.processing_started_at is None or evidence.processing_attempt_id is None:
            raise HTTPException(409, "The legacy attempt has no reliable start time or ID; recovery requires review.")
        if now - _utc(evidence.processing_started_at) < ABANDONED_AFTER:
            raise HTTPException(409, "The current processing attempt is too recent to recover.")
    elif status not in {"pending", "failed"}:
        raise HTTPException(409, "Only pending or failed evidence can be processed.")
    elif recover_abandoned:
        raise HTTPException(409, "Recovery applies only to an abandoned processing attempt.")
    if evidence.processing_attempt_count >= MAX_PROCESSING_ATTEMPTS:
        raise HTTPException(409, "The processing attempt limit has been reached.")


def _processing_lock_key(evidence_id):
    return int.from_bytes(blake2b(f"evidence-processing:{evidence_id}".encode(), digest_size=8).digest(),
                          "big", signed=True)


def _processing_lock_observed(db, evidence_id):
    """Observe the session lock without acquiring it or checking out another connection."""
    if db.get_bind().dialect.name != "postgresql":
        return False
    key = _processing_lock_key(evidence_id) & ((1 << 64) - 1)
    return bool(db.scalar(text("""SELECT EXISTS (
        SELECT 1 FROM pg_locks WHERE locktype = 'advisory' AND granted
          AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
          AND classid::bigint = :high AND objid::bigint = :low AND objsubid = 1
    )"""), {"high": key >> 32, "low": key & 0xffffffff}))


def processing_eligibility(db, evidence_id, worker_id):
    """Read-only snapshot for display only. Processing must acquire locks and recheck."""
    from app.models import TaskInstance, TaskAssignment

    try:
        evidence = retrieve_evidence(db, evidence_id, worker_id)
        instance = db.scalar(select(TaskInstance).join(TaskAssignment).where(
            TaskAssignment.id == evidence.assignment_id, TaskAssignment.worker_id == worker_id,
        ).order_by(TaskInstance.created_at.desc(), TaskInstance.id.desc()).limit(1))
        if instance is None or instance.id != evidence.task_instance_id:
            raise HTTPException(409, "Evidence does not belong to the current task instance.")
        if instance.status not in {"pending", "in_progress"}:
            raise HTTPException(409, "This task is already submitted or completed.")
        if _processing_lock_observed(db, evidence_id):
            raise HTTPException(409, "A processing attempt is still running for this evidence.")
        status = evidence.processing_status
        check_processing_eligibility(db, evidence, recover_abandoned=status == "processing")
        action = {"pending": "process", "failed": "retry", "processing": "recover"}[status]
        return {"action": action, "reason": None}
    except HTTPException as exc:
        if exc.status_code != 409:
            raise
        return {"action": None, "reason": str(exc.detail)}
    finally:
        db.rollback()


def finalize_processing(db, evidence_id, worker_id, attempt_id, updates):
    """Fence both success and failure writes against the current attempt."""
    try:
        evidence = retrieve_evidence(db, evidence_id, worker_id)
        lock_evidence_task(db, evidence)
        if (attempt_id is None or evidence.processing_status != "processing"
                or evidence.processing_attempt_id != attempt_id):
            raise HTTPException(409, "This processing attempt no longer owns the evidence.")
        prepare_evidence_reprocessing(db, evidence)
        status = updates.get("processing_status")
        if status not in {"processed", "failed"}:
            raise ValueError("Invalid processing result status.")
        # A failure without new extraction must not erase earlier partial results.
        for key in ("processing_status", "extracted_information", "quality_flags", "confidence"):
            if key in updates:
                setattr(evidence, key, updates[key])
        db.commit()
        return {"status": status, "evidence_id": str(evidence_id), "processing_status": status,
                **{k: v for k, v in updates.items() if k != "processing_status"}}
    except Exception:
        db.rollback()
        raise


def run_processing(db, evidence_id, worker_id, root: Path, extract, *, recover_abandoned=False):
    with processing_liveness_lock(db, evidence_id):
        return _run_processing(db, evidence_id, worker_id, root, extract, recover_abandoned=recover_abandoned)


def _run_processing(db, evidence_id, worker_id, root: Path, extract, *, recover_abandoned=False):
    attempt_id, stored_path = claim_processing(db, evidence_id, worker_id,
                                               recover_abandoned=recover_abandoned)
    try:
        path = Path(stored_path).resolve()
        try:
            path.relative_to(root.resolve())
        except ValueError:
            updates = {"processing_status": "failed", "quality_flags": {"processing_error": "Invalid evidence storage path."}}
        else:
            if not path.is_file():
                updates = {"processing_status": "failed", "quality_flags": {"processing_error": "Stored evidence file is missing."}}
            else:
                updates = safe_analysis(extract(path))
    except Exception:
        finalize_processing(db, evidence_id, worker_id, attempt_id, {
            "processing_status": "failed",
            "quality_flags": {"processing_error": "Evidence processing failed unexpectedly."},
        })
        raise RuntimeError("Evidence processing failed unexpectedly.") from None
    return finalize_processing(db, evidence_id, worker_id, attempt_id, updates)
