from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import UUID

from app.models import Evidence
from app.services.evidence_processing import ABANDONED_AFTER, MAX_PROCESSING_ATTEMPTS, claim_processing
from test_evidence_association import upload_context
from test_evidence_replacements import upload


def test_read_only_eligibility_matches_processing_policy(upload_context):
    client, sessions, _, worker, ids = upload_context
    evidence = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    url = f"/api/evidence/{evidence}/processing-eligibility"

    def eligibility():
        response = client.get(url, params={"worker_id": str(worker)})
        assert response.status_code == 200
        return response.json()

    assert eligibility()["action"] == "process"
    with sessions() as db:
        attempt, _ = claim_processing(db, evidence, worker)
    assert eligibility()["action"] is None
    with sessions.begin() as db:
        row = db.get(Evidence, evidence)
        row.processing_started_at = datetime.now(timezone.utc) - ABANDONED_AFTER - timedelta(minutes=1)
    assert eligibility()["action"] == "recover"

    with patch("app.services.evidence_processing._processing_lock_observed", return_value=True):
        assert eligibility()["action"] is None
    with sessions.begin() as db:
        row = db.get(Evidence, evidence)
        row.processing_status = "failed"
        row.processing_attempt_count = MAX_PROCESSING_ATTEMPTS - 1
    assert eligibility()["action"] == "retry"
    with sessions.begin() as db:
        db.get(Evidence, evidence).processing_attempt_count = MAX_PROCESSING_ATTEMPTS
    blocked = eligibility()
    assert blocked["action"] is None and "limit" in blocked["reason"]
    with sessions() as db:
        row = db.get(Evidence, evidence)
        assert row.processing_attempt_id == attempt
        assert row.processing_status == "failed" and row.processing_attempt_count == MAX_PROCESSING_ATTEMPTS
