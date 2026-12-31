"""Processing claims on PostgreSQL; requires the isolated test database."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.db.session import SessionLocal
from app.models import Evidence
from app.services.evidence_processing import (
    ABANDONED_AFTER, MAX_PROCESSING_ATTEMPTS, claim_processing, finalize_processing,
    processing_eligibility, processing_liveness_lock, run_processing,
)
import app.services.evidence_processing as processing
from test_postgres_concurrency import pg, parallel, upload

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_CONCURRENCY_TESTS") != "1",
    reason="Requires isolated ai_worker_test PostgreSQL database",
)


@pytest.mark.parametrize("recovery", [False, True])
def test_parallel_claims_have_one_owner(pg, recovery):
    with SessionLocal() as db:
        evidence = UUID(upload(db, pg)["evidence_id"])
        first, _ = claim_processing(db, evidence, pg.workers[0])
        if recovery:
            row = db.get(Evidence, evidence)
            row.processing_started_at = datetime.now(timezone.utc) - ABANDONED_AFTER - timedelta(minutes=1)
            db.commit()
        else:
            finalize_processing(db, evidence, pg.workers[0], first, {"processing_status": "failed"})

    def claim(db):
        return claim_processing(db, evidence, pg.workers[0], recover_abandoned=recovery)

    results = parallel(claim, claim)
    assert sorted(status for status, _ in results) == [200, 409]
    with SessionLocal() as db:
        row = db.get(Evidence, evidence)
        assert row.processing_attempt_count == 2 and row.processing_attempt_id != first


def test_parallel_retry_limit_cannot_be_bypassed(pg):
    with SessionLocal() as db:
        evidence = UUID(upload(db, pg)["evidence_id"])
        row = db.get(Evidence, evidence)
        row.processing_status = "failed"
        row.processing_attempt_count = MAX_PROCESSING_ATTEMPTS - 1
        db.commit()

    def claim(db):
        return claim_processing(db, evidence, pg.workers[0])

    assert sorted(status for status, _ in parallel(claim, claim)) == [200, 409]
    with SessionLocal() as db:
        assert db.get(Evidence, evidence).processing_attempt_count == MAX_PROCESSING_ATTEMPTS


def test_old_but_live_attempt_cannot_be_recovered(pg):
    with SessionLocal() as db:
        evidence = UUID(upload(db, pg)["evidence_id"])
        attempt, _ = claim_processing(db, evidence, pg.workers[0])
        row = db.get(Evidence, evidence)
        row.processing_started_at = datetime.now(timezone.utc) - ABANDONED_AFTER - timedelta(minutes=1)
        db.commit()
        with processing_liveness_lock(db, evidence):
            with pytest.raises(HTTPException) as exc:
                run_processing(db, evidence, pg.workers[0], pg.directory,
                               lambda _: {"processing_status": "failed"}, recover_abandoned=True)
            assert exc.value.status_code == 409
        assert db.get(Evidence, evidence).processing_attempt_id == attempt


def test_eligibility_observes_live_lock_without_claiming_it(pg):
    with SessionLocal() as db:
        evidence = UUID(upload(db, pg)["evidence_id"])
        attempt, _ = claim_processing(db, evidence, pg.workers[0])
        row = db.get(Evidence, evidence)
        row.processing_started_at = datetime.now(timezone.utc) - ABANDONED_AFTER - timedelta(minutes=1)
        db.commit()

    def check():
        with SessionLocal() as db:
            return processing_eligibility(db, evidence, pg.workers[0])

    with SessionLocal() as db, processing_liveness_lock(db, evidence):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: check(), range(2)))
        assert all(r["action"] is None and "still running" in r["reason"] for r in results)
    assert check()["action"] == "recover"
    with SessionLocal() as db:
        assert db.get(Evidence, evidence).processing_attempt_id == attempt


def test_claim_can_run_while_concurrent_eligibility_reads_are_in_flight(pg, monkeypatch):
    with SessionLocal() as db:
        evidence = UUID(upload(db, pg)["evidence_id"])
    observed = Barrier(3)
    release = Event()
    original = processing._processing_lock_observed

    def pause_observation(db, evidence_id):
        result = original(db, evidence_id)
        observed.wait(timeout=10)
        assert release.wait(10)
        return result

    monkeypatch.setattr(processing, "_processing_lock_observed", pause_observation)

    def check():
        with SessionLocal() as db:
            return processing_eligibility(db, evidence, pg.workers[0])

    with ThreadPoolExecutor(max_workers=2) as pool:
        reads = [pool.submit(check) for _ in range(2)]
        try:
            observed.wait(timeout=10)
            with SessionLocal() as db:
                result = run_processing(db, evidence, pg.workers[0], pg.directory,
                                        lambda _: {"processing_status": "failed"})
            assert result["processing_status"] == "failed"
        finally:
            release.set()
        for read in reads:
            read.result(timeout=10)  # Advisory snapshots may already be out of date.
    with SessionLocal() as db:
        assert db.get(Evidence, evidence).processing_attempt_count == 1
