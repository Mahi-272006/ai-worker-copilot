"""PostgreSQL checks for batched reports and interrupted processing."""
import os
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.db.session import SessionLocal
from app.graph.multimodal_evidence import build_multimodal_evidence_graph
from app.models import Evidence, TaskAssignment
from app.services.task_workflow import task_report, worker_summary
from test_postgres_concurrency import pg, upload, complete, submit

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_CONCURRENCY_TESTS") != "1",
    reason="Set RUN_POSTGRES_CONCURRENCY_TESTS=1 for isolated PostgreSQL checks",
)


def test_batched_summary_matches_individual_reports(pg):
    with SessionLocal() as db:
        db.get(TaskAssignment, pg.assignments[1]).worker_id = pg.workers[0]
        db.commit()
        upload(db, pg)
    with SessionLocal() as db:
        summary = worker_summary(db, pg.workers[0])
        assert len(summary.tasks) == 2
        for report in summary.tasks:
            individual = task_report(db, pg.workers[0], report.assignment_id)
            assert report.model_dump() == individual.model_dump()


def test_abrupt_processing_interruption_remains_blocked(pg, monkeypatch):
    monkeypatch.setattr("app.services.image_evidence_integration.EVIDENCE_DIR", pg.directory)
    with SessionLocal() as db:
        complete(db, pg)
        evidence_id = UUID(upload(db, pg)["evidence_id"])
    with patch("app.services.image_evidence_integration.analyze_uploaded_image", side_effect=SystemExit):
        with SessionLocal() as db, pytest.raises(SystemExit):
            build_multimodal_evidence_graph(db).invoke({
                "evidence_id": evidence_id, "worker_id": pg.workers[0],
                "expected_component": "fixture"})
    with SessionLocal() as db:
        assert db.get(Evidence, evidence_id).processing_status == "processing"
        with pytest.raises(HTTPException) as exc:
            submit(db, pg)
        assert exc.value.status_code == 409
    print("Interrupted processing remains processing; submission blocked. Recovery requires intervention.")
