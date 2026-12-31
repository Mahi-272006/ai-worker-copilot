"""Opt-in PostgreSQL tests. Only rows created by this fixture are removed."""

import os
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Barrier, Event
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from starlette.datastructures import Headers

from app.db.session import SessionLocal, engine
from app.models import (
    Worker, TaskTemplate, TaskAssignment, TaskInstance, ChecklistItem,
    TaskChecklistProgress, Evidence, EvidenceValidation, EvidenceClarification,
)
from app.services.evidence import upload_evidence
from app.graph.multimodal_evidence import build_multimodal_evidence_graph
from app.services.task_workflow import (
    record_clarification, submit_task, task_report, update_progress,
)
from app.services.validation import validate_evidence
from app.tools.assess_evidence_confidence import extraction_fingerprint

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_CONCURRENCY_TESTS") != "1",
    reason="Set RUN_POSTGRES_CONCURRENCY_TESTS=1 to run isolated PostgreSQL tests",
)


@pytest.fixture
def pg(tmp_path, monkeypatch, request):
    assert engine.dialect.name == "postgresql", "PostgreSQL is required"
    assert engine.url.database == "ai_worker_test", "Refusing to use a non-test database"
    monkeypatch.setattr("app.services.evidence_storage.EVIDENCE_DIR", tmp_path)
    required = getattr(request, "param", False)
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "e8b6f4c219ad"
        workers = [
            Worker(employee_id=f"pg-{uuid4().hex}", name="Concurrency fixture",
                   role="Test", region="Test") for _ in range(2)
        ]
        template = TaskTemplate(version=1, title="Concurrency fixture")
        items = [
            ChecklistItem(position=i, title=f"Item {i}", requires_evidence=required and i == 0)
            for i in range(2)
        ]
        template.items = items
        assignments = [
            TaskAssignment(worker=w, template=template, assigned_at=now, due_at=now,
                           location="Test", priority="Low") for w in workers
        ]
        instances = [TaskInstance(assignment=a) for a in assignments]
        db.add_all(instances)
        db.flush()
        data = SimpleNamespace(
            workers=[w.id for w in workers], assignments=[a.id for a in assignments],
            instances=[i.id for i in instances], items=[i.id for i in items],
            template=template.id, directory=tmp_path,
        )
        db.commit()
    try:
        yield data
    finally:
        # These IDs originate exclusively from the committed fixture above.
        paths = []
        with SessionLocal.begin() as db:
            paths = list(db.scalars(select(Evidence.storage_path).where(
                Evidence.assignment_id.in_(data.assignments))))
            evidence_ids = list(db.scalars(select(Evidence.id).where(
                Evidence.assignment_id.in_(data.assignments))))
            if evidence_ids:
                db.execute(delete(EvidenceClarification).where(
                    EvidenceClarification.evidence_id.in_(evidence_ids)))
                db.execute(delete(EvidenceValidation).where(
                    EvidenceValidation.evidence_id.in_(evidence_ids)))
                db.execute(delete(Evidence).where(Evidence.id.in_(evidence_ids)))
            db.execute(delete(TaskChecklistProgress).where(
                TaskChecklistProgress.instance_id.in_(data.instances)))
            db.execute(delete(TaskInstance).where(TaskInstance.id.in_(data.instances)))
            db.execute(delete(TaskAssignment).where(TaskAssignment.id.in_(data.assignments)))
            db.execute(delete(ChecklistItem).where(ChecklistItem.id.in_(data.items)))
            db.execute(delete(TaskTemplate).where(TaskTemplate.id == data.template))
            db.execute(delete(Worker).where(Worker.id.in_(data.workers)))
        for name in paths:
            path = Path(name).resolve()
            if path.parent == tmp_path.resolve():
                path.unlink(missing_ok=True)


def parallel(*operations):
    barrier = Barrier(len(operations))

    def run(operation):
        with SessionLocal() as db:
            db.execute(text("SET LOCAL lock_timeout = '10s'"))
            db.execute(text("SET LOCAL statement_timeout = '20s'"))
            barrier.wait(timeout=10)
            try:
                return (200, operation(db))
            except HTTPException as exc:
                db.rollback()
                return (exc.status_code, None)

    with ThreadPoolExecutor(max_workers=len(operations)) as pool:
        futures = [pool.submit(run, operation) for operation in operations]
        return [f.result(timeout=30) for f in futures]


def upload(db, pg, index=0):
    file = UploadFile(BytesIO(b"identical fixture bytes"), filename="same.png",
                      headers=Headers({"content-type": "image/png"}))
    return upload_evidence(db, pg.workers[index], pg.assignments[index],
                           pg.instances[index], file, "image", pg.items[0])


def progress(db, pg, item=0, index=0):
    return update_progress(db, pg.workers[index], pg.assignments[index],
                           pg.items[item], "complete")


def submit(db, pg, index=0):
    return submit_task(db, pg.workers[index], pg.assignments[index])


def complete(db, pg, index=0):
    progress(db, pg, 0, index)
    progress(db, pg, 1, index)


def test_parallel_uploads_same_filename_and_content(pg):
    results = parallel(lambda db: upload(db, pg), lambda db: upload(db, pg),
                       lambda db: upload(db, pg, 1))
    assert sorted(r[0] for r in results[:2]) == [200, 409]
    assert results[2][0] == 200
    ids = [r[1]["evidence_id"] for r in results if r[0] == 200]
    assert len(set(ids)) == 2
    with SessionLocal() as db:
        rows = db.scalars(select(Evidence).where(Evidence.assignment_id.in_(pg.assignments))).all()
        assert len(rows) == 2
        assert len({r.storage_path for r in rows}) == 2
        assert all(Path(r.storage_path).read_bytes() == b"identical fixture bytes" for r in rows)
        assert all((r.worker_id, r.task_instance_id) ==
                   (pg.workers[pg.assignments.index(r.assignment_id)],
                    pg.instances[pg.assignments.index(r.assignment_id)]) for r in rows)
    print("Uploads: duplicate item rejected; independent task stored separately.")


def test_parallel_same_and_sequential_checklist_items(pg):
    results = parallel(lambda db: progress(db, pg), lambda db: progress(db, pg))
    assert sorted(r[0] for r in results) == [200, 409]
    with SessionLocal() as db:
        first = db.scalars(select(TaskChecklistProgress).where(
            TaskChecklistProgress.instance_id == pg.instances[0])).all()
        assert len(first) == 1 and first[0].completed_at is not None
        timestamp = first[0].completed_at
    results2 = parallel(lambda db: progress(db, pg, 0), lambda db: progress(db, pg, 1))
    assert [r[0] for r in results2] == [409, 200]
    with SessionLocal() as db:
        assert db.get(TaskChecklistProgress, first[0].id).completed_at == timestamp
        report = task_report(db, pg.workers[0], pg.assignments[0])
        assert report.completed_items == 2
    print("Checklist: same item 1 success/1 conflict; repeat 1 conflict, next item 1 success.")


def test_parallel_different_items_respect_order(pg):
    results = parallel(lambda db: progress(db, pg, 0), lambda db: progress(db, pg, 1))
    assert results[0][0] == 200 and results[1][0] in {200, 409}
    with SessionLocal() as db:
        report = task_report(db, pg.workers[0], pg.assignments[0])
        assert report.checklist[0].status == "complete"
        if report.checklist[1].status == "complete":
            assert report.checklist[0].completed_at <= report.checklist[1].completed_at
    print(f"Different items: statuses {[r[0] for r in results]}; ordering preserved.")


def test_parallel_submissions_and_independent_tasks(pg):
    with SessionLocal() as db:
        complete(db, pg)
        complete(db, pg, 1)
    results = parallel(lambda db: submit(db, pg), lambda db: submit(db, pg),
                       lambda db: submit(db, pg, 1))
    assert sorted(r[0] for r in results[:2]) == [200, 409]
    assert results[2][0] == 200
    with SessionLocal() as db:
        tasks = [db.get(TaskInstance, i) for i in pg.instances]
        assert all(t.status == "submitted" and t.submitted_at and not t.completed_at for t in tasks)
        stamp = tasks[0].submitted_at
        with pytest.raises(HTTPException) as exc:
            submit(db, pg)
        assert exc.value.status_code == 409
        assert db.get(TaskInstance, pg.instances[0]).submitted_at == stamp
    print("Submissions: same task 1 success/1 conflict; separate task success; repeat conflict.")


def test_upload_and_submission_race(pg):
    with SessionLocal() as db:
        complete(db, pg)
    results = parallel(lambda db: upload(db, pg), lambda db: submit(db, pg))
    assert sorted(r[0] for r in results) == [200, 409]
    with SessionLocal() as db:
        instance = db.get(TaskInstance, pg.instances[0])
        rows = db.scalars(select(Evidence).where(Evidence.assignment_id == pg.assignments[0])).all()
        if results[0][0] == 200:
            assert instance.status == "in_progress" and len(rows) == 1
        else:
            assert instance.status == "submitted" and not rows
    print(f"Upload/submission: statuses {[r[0] for r in results]}; no closed-task upload.")


def test_progress_submission_race(pg):
    with SessionLocal() as db:
        progress(db, pg, 0)
    results = parallel(lambda db: progress(db, pg, 1), lambda db: submit(db, pg))
    assert results[0][0] == 200 and results[1][0] in {200, 409}
    with SessionLocal() as db:
        report = task_report(db, pg.workers[0], pg.assignments[0])
        assert report.completed_items == 2
        if report.status == "submitted":
            assert report.submitted_at >= report.checklist[1].completed_at
    print(f"Progress/submission: statuses {[r[0] for r in results]}; no premature submission.")


def test_report_waits_for_progress_transaction(pg):
    locked, release, reading = Event(), Event(), Event()

    def writer():
        with SessionLocal() as db:
            original = db.flush

            def paused_flush(*args, **kwargs):
                locked.set()
                assert release.wait(10)
                return original(*args, **kwargs)

            with patch.object(db, "flush", side_effect=paused_flush):
                return progress(db, pg)

    def reader():
        with SessionLocal() as db:
            reading.set()
            return task_report(db, pg.workers[0], pg.assignments[0])

    with ThreadPoolExecutor(max_workers=2) as pool:
        write = pool.submit(writer)
        assert locked.wait(10)
        read = pool.submit(reader)
        assert reading.wait(10)
        try:
            with pytest.raises(TimeoutError):
                read.result(timeout=0.3)
        finally:
            release.set()
        write.result(timeout=10)
        report = read.result(timeout=10)
    assert report.completed_items == 1 and report.status == "in_progress"
    print("Reporting: reader waited for writer and observed one committed item.")


def processed(db, pg, confidence=0.95):
    result = upload(db, pg)
    from uuid import UUID
    evidence = db.get(Evidence, UUID(result["evidence_id"]))
    evidence.processing_status = "processed"
    evidence.extracted_information = {"observation": "fixture"}
    evidence.confidence = confidence
    evidence.quality_flags = {"ocr_status": "success", "extraction_status": "success"}
    db.commit()
    return evidence.id


def accepted_result(**kwargs):
    return {"validation_status": "accepted", "checks_passed": ["fixture"],
            "issues": [], "requires_worker_confirmation": False,
            "requires_supervisor_review": False, "completeness_result": None}


@pytest.mark.parametrize("pg", [True], indirect=True)
def test_validation_and_submission_serialize(pg):
    with SessionLocal() as db:
        evidence_id = processed(db, pg)
        with patch("app.services.validation.ValidationAgent.validate", side_effect=accepted_result):
            validate_evidence(db, evidence_id, pg.workers[0])
        complete(db, pg)

    validating, release, submitting = Event(), Event(), Event()

    def paused_validation(**kwargs):
        validating.set()
        assert release.wait(10)
        return accepted_result()

    def validate():
        with SessionLocal() as db:
            return validate_evidence(db, evidence_id, pg.workers[0], require_human_review=True)

    def submission():
        with SessionLocal() as db:
            submitting.set()
            try:
                submit(db, pg)
            except HTTPException as exc:
                return exc.status_code
            return 200

    with patch("app.services.validation.ValidationAgent.validate", side_effect=paused_validation):
        with ThreadPoolExecutor(max_workers=2) as pool:
            validation = pool.submit(validate)
            assert validating.wait(10)
            submission_result = pool.submit(submission)
            assert submitting.wait(10)
            try:
                with pytest.raises(TimeoutError):
                    submission_result.result(timeout=0.3)
            finally:
                release.set()
            assert validation.result(timeout=10)["validation_status"] == "requires_supervisor_review"
            assert submission_result.result(timeout=10) == 409
    with SessionLocal() as db:
        report = task_report(db, pg.workers[0], pg.assignments[0])
        assert report.status == "in_progress" and report.requires_supervisor_review
    print("Validation/submission: submission waited and rejected persisted human review.")


def test_parallel_confirmation_is_idempotent_and_snapshot_bound(pg):
    with SessionLocal() as db:
        evidence_id = processed(db, pg, confidence=None)
        evidence = db.get(Evidence, evidence_id)
        validation = EvidenceValidation(
            evidence_id=evidence_id, validation_status="needs_clarification",
            extraction_fingerprint=extraction_fingerprint(
                evidence.extracted_information, evidence.confidence, evidence.quality_flags),
            checks_passed=[], issues=[{"field": "confidence",
                "issue": "Evidence confidence score is unavailable.", "severity": "medium"}],
            requires_worker_confirmation=True, requires_supervisor_review=False,
        )
        db.add(validation)
        db.commit()
        validation_id = validation.id

    def confirm(db):
        return record_clarification(db, pg.workers[0], pg.assignments[0], evidence_id,
                                    "Confirmed", validation_id)

    results = parallel(confirm, confirm)
    assert [r[0] for r in results] == [200, 200]
    assert results[0][1].id == results[1][1].id
    with SessionLocal() as db:
        rows = db.scalars(select(EvidenceClarification).where(
            EvidenceClarification.evidence_id == evidence_id)).all()
        assert len(rows) == 1 and rows[0].confirmed_validation_id == validation_id
        evidence = db.get(Evidence, evidence_id)
        evidence.extracted_information = {"observation": "changed fixture"}
        db.commit()
        with pytest.raises(HTTPException) as exc:
            confirm(db)
        assert exc.value.status_code == 409
    print("Confirmations: 2 requests, 1 snapshot-linked record; stale snapshot rejected.")


def test_upload_rollback_removes_file_and_session_recovers(pg):
    with SessionLocal() as db:
        with patch.object(db, "flush", side_effect=RuntimeError("fixture failure")):
            with pytest.raises(RuntimeError):
                upload(db, pg)
        assert db.scalar(text("SELECT 1")) == 1
        assert not list(pg.directory.iterdir())
        assert db.get(TaskInstance, pg.instances[0]).status == "pending"
        assert not db.scalars(select(Evidence).where(
            Evidence.assignment_id == pg.assignments[0])).all()
        upload(db, pg)
    print("Upload rollback: no row/file after failure; same session subsequently uploaded.")


def test_storage_failure_leaves_no_database_changes(pg):
    with SessionLocal() as db:
        with patch("app.services.evidence.save_evidence_file", side_effect=OSError("fixture failure")):
            with pytest.raises(HTTPException) as exc:
                upload(db, pg)
        assert exc.value.status_code == 503
        assert db.scalar(text("SELECT 1")) == 1
        assert db.get(TaskInstance, pg.instances[0]).status == "pending"
        assert not db.scalars(select(Evidence).where(
            Evidence.assignment_id == pg.assignments[0])).all()
        upload(db, pg)
    print("Storage failure: no evidence row; subsequent upload succeeded.")


@pytest.mark.parametrize("operation", ["progress", "submission", "validation", "confirmation"])
def test_write_failure_rolls_back_and_session_recovers(pg, operation):
    with SessionLocal() as db:
        evidence_id = processed(db, pg) if operation in {"validation", "confirmation"} else None
        validation_id = None
        if operation == "submission":
            complete(db, pg)
        if operation == "confirmation":
            evidence = db.get(Evidence, evidence_id)
            evidence.confidence = None
            db.flush()
            validation = EvidenceValidation(
                evidence_id=evidence_id, validation_status="needs_clarification",
                extraction_fingerprint=extraction_fingerprint(
                    evidence.extracted_information, None, evidence.quality_flags),
                issues=[{"field": "confidence", "issue": "Evidence confidence score is unavailable."}],
                checks_passed=[], requires_worker_confirmation=True,
            )
            db.add(validation)
            db.commit()
            validation_id = validation.id

        def invoke():
            if operation == "progress":
                return progress(db, pg)
            if operation == "submission":
                return submit(db, pg)
            if operation == "validation":
                return validate_evidence(db, evidence_id, pg.workers[0])
            return record_clarification(db, pg.workers[0], pg.assignments[0], evidence_id,
                                        "Confirmed", validation_id)

        with patch("app.services.validation.ValidationAgent.validate", side_effect=accepted_result):
            with patch.object(db, "flush", side_effect=RuntimeError("fixture failure")):
                with pytest.raises(RuntimeError):
                    invoke()
            assert db.scalar(text("SELECT 1")) == 1
        with SessionLocal() as check:
            task = check.get(TaskInstance, pg.instances[0])
            expected_status = "pending" if operation == "progress" else "in_progress"
            assert task.status == expected_status and task.submitted_at is None
            if operation == "progress":
                assert not check.scalars(select(TaskChecklistProgress).where(
                    TaskChecklistProgress.instance_id == task.id)).all()
            if operation == "validation":
                assert not check.scalars(select(EvidenceValidation).where(
                    EvidenceValidation.evidence_id == evidence_id)).all()
            if operation == "confirmation":
                assert not check.scalars(select(EvidenceClarification).where(
                    EvidenceClarification.evidence_id == evidence_id)).all()
    print(f"{operation}: injected flush failure rolled back; session recovered.")


def test_foreign_key_failure_and_recovery(pg):
    with SessionLocal() as db:
        db.add(EvidenceValidation(evidence_id=uuid4(), validation_status="pending",
                                  checks_passed=[], issues=[]))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
        assert db.scalar(text("SELECT 1")) == 1
        upload(db, pg)
    print("Foreign key: invalid evidence reference rejected; session recovered.")


def test_processing_excludes_duplicate_and_blocks_submission(pg, monkeypatch):
    from uuid import UUID

    monkeypatch.setattr("app.services.image_evidence_integration.EVIDENCE_DIR", pg.directory)
    with SessionLocal() as db:
        complete(db, pg)
        evidence_id = UUID(upload(db, pg)["evidence_id"])
    analyzing, release = Event(), Event()

    def fail_analysis(**kwargs):
        analyzing.set()
        assert release.wait(10)
        raise RuntimeError("fixture analysis failure")

    def process():
        with SessionLocal() as db:
            graph = build_multimodal_evidence_graph(db)
            return graph.invoke({"evidence_id": evidence_id, "worker_id": pg.workers[0],
                                 "expected_component": "fixture"})

    with patch("app.services.image_evidence_integration.analyze_uploaded_image",
               side_effect=fail_analysis):
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(process)
            assert analyzing.wait(10)
            try:
                with SessionLocal() as db:
                    graph = build_multimodal_evidence_graph(db)
                    with pytest.raises(HTTPException) as exc:
                        graph.invoke({"evidence_id": evidence_id, "worker_id": pg.workers[0],
                                      "expected_component": "fixture"})
                    assert exc.value.status_code == 409
                    with pytest.raises(HTTPException) as exc:
                        submit(db, pg)
                    assert exc.value.status_code == 409
            finally:
                release.set()
            with pytest.raises(RuntimeError):
                future.result(timeout=10)
    with SessionLocal() as db:
        assert db.get(Evidence, evidence_id).processing_status == "failed"
        assert db.get(TaskInstance, pg.instances[0]).status == "in_progress"
    print("Processing: duplicate and submission rejected; failed analysis persisted as failed.")
