import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models import (
    Worker, TaskTemplate, ChecklistItem, TaskAssignment, TaskInstance,
    TaskChecklistProgress, Evidence, EvidenceValidation,
)
from app.services.task_workflow import (
    task_report, update_progress, submit_task, worker_summary, record_clarification,
)
from app.tools.assess_evidence_confidence import extraction_fingerprint


class TaskWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        now = datetime.now(timezone.utc)
        self.worker = Worker(employee_id="test", name="Worker", role="Technician", region="North")
        template = TaskTemplate(version=1, title="Inspection", description="Test")
        self.first = ChecklistItem(position=0, title="Inspect", instructions="Record findings",
                                   requires_evidence=True)
        self.second = ChecklistItem(position=1, title="Review", instructions="Review record",
                                    requires_evidence=False)
        template.items = [self.first, self.second]
        self.assignment = TaskAssignment(worker=self.worker, template=template, assigned_at=now,
                                         due_at=now + timedelta(days=1), location="Site", priority="High")
        self.instance = TaskInstance(assignment=self.assignment)
        self.db.add(self.instance)
        self.db.commit()
        self.worker_id, self.assignment_id = self.worker.id, self.assignment.id

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def evidence(self, *, status="processed", information=None, item=True):
        e = Evidence(
            worker_id=self.worker_id, assignment_id=self.assignment_id, task_instance_id=self.instance.id,
            checklist_item_id=self.first.id if item else None, evidence_type="document",
            original_filename="test.txt", storage_path="test.txt", mime_type="text/plain", file_size=4,
            processing_status=status, extracted_information=information or {"observation": "visible"},
        )
        self.db.add(e)
        self.db.commit()
        return e

    def validation(self, evidence, status="accepted", review=False, confirmation=False):
        validation = EvidenceValidation(
            evidence_id=evidence.id, validation_status=status, checks_passed=[], issues=[],
            requires_supervisor_review=review, requires_worker_confirmation=confirmation,
            extraction_fingerprint=extraction_fingerprint(evidence.extracted_information, evidence.confidence, evidence.quality_flags),
        )
        self.db.add(validation)
        self.db.commit()
        return validation

    def complete_items(self):
        update_progress(self.db, self.worker_id, self.assignment_id, self.first.id, "complete")
        update_progress(self.db, self.worker_id, self.assignment_id, self.second.id, "complete")

    def test_submission_requires_validated_evidence_and_separate_submission(self):
        with self.assertRaises(HTTPException) as error:
            update_progress(self.db, self.worker_id, self.assignment_id, self.first.id, "complete")
        self.assertEqual(error.exception.status_code, 409)
        e = self.evidence()
        self.validation(e)
        self.complete_items()
        report = submit_task(self.db, self.worker_id, self.assignment_id)
        self.assertEqual(report.status, "submitted")
        self.assertIsNotNone(report.submitted_at)
        self.assertIsNone(report.completed_at)
        self.assertEqual(report.completed_items, 2)
        self.assertFalse(report.can_submit)
        with self.assertRaises(HTTPException):
            submit_task(self.db, self.worker_id, self.assignment_id)
        with self.assertRaises(HTTPException):
            update_progress(self.db, self.worker_id, self.assignment_id, self.second.id, "attention")

    def test_order_ownership_and_missing_instance(self):
        with self.assertRaises(HTTPException) as error:
            task_report(self.db, uuid4(), self.assignment_id)
        self.assertEqual(error.exception.status_code, 404)
        with self.assertRaises(HTTPException):
            update_progress(self.db, self.worker_id, self.assignment_id, self.second.id, "complete")
        self.assertEqual(len(worker_summary(self.db, self.worker_id).tasks), 1)
        self.assertEqual(task_report(self.db, self.worker_id, self.assignment_id).next_item_id, self.first.id)

    def test_processing_confirmation_and_review_block(self):
        e = self.evidence(status="processing")
        with self.assertRaises(HTTPException):
            update_progress(self.db, self.worker_id, self.assignment_id, self.first.id, "complete")
        e.processing_status = "processed"
        self.db.commit()
        self.validation(e, confirmation=True)
        with self.assertRaises(HTTPException):
            update_progress(self.db, self.worker_id, self.assignment_id, self.first.id, "complete")
        self.validation(e, "requires_supervisor_review", review=True)
        self.validation(e)
        report = task_report(self.db, self.worker_id, self.assignment_id)
        self.assertTrue(report.requires_supervisor_review)
        with self.assertRaises(HTTPException):
            update_progress(self.db, self.worker_id, self.assignment_id, self.first.id, "complete")

    def test_readings_and_unlinked_evidence_cannot_clear_review(self):
        e = self.evidence(information={"measurements": [{"value": 12}]})
        self.validation(e)
        self.assertTrue(task_report(self.db, self.worker_id, self.assignment_id).requires_supervisor_review)
        with self.assertRaises(HTTPException):
            update_progress(self.db, self.worker_id, self.assignment_id, self.first.id, "complete")

    def test_unlinked_evidence_blocks_submission(self):
        self.validation(self.evidence())
        self.complete_items()
        self.validation(self.evidence(item=False))
        report = task_report(self.db, self.worker_id, self.assignment_id)
        self.assertIn("unlinked_evidence", [b.code for b in report.blockers])
        with self.assertRaises(HTTPException):
            submit_task(self.db, self.worker_id, self.assignment_id)

    def test_missing_instance_is_reported_in_summary(self):
        self.db.delete(self.instance)
        self.db.commit()
        self.db.expire_all()
        summary = worker_summary(self.db, self.worker_id)
        self.assertEqual(summary.tasks, [])
        self.assertEqual(summary.missing_instance_assignment_ids, [self.assignment_id])

    def test_clarification_is_recorded_without_approving_evidence(self):
        e = self.evidence()
        validation = self.validation(e, "needs_clarification", confirmation=True)
        response = record_clarification(self.db, self.worker_id, self.assignment_id, e.id, "Additional context.",
                                        requested_validation_id=validation.id)
        self.validation(e)
        report = task_report(self.db, self.worker_id, self.assignment_id)
        self.assertEqual(report.evidence[0].clarifications[0].id, response.id)
        self.assertTrue(report.evidence[0].requires_worker_confirmation)
        with self.assertRaises(HTTPException):
            update_progress(self.db, self.worker_id, self.assignment_id, self.first.id, "complete")
        with self.assertRaises(HTTPException):
            record_clarification(self.db, uuid4(), self.assignment_id, e.id, "Other worker")


if __name__ == "__main__":
    unittest.main()
