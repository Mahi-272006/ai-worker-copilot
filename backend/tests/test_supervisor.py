import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.graph.supervisor import build_supervisor_graph
from app.schemas.supervisor import RouteDecision, Specialist, SupervisorIntent
from app.services.supervisor_safety import guidance_evidence_gate, needs_human_review
from app.services.validation import validate_evidence


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.worker = uuid4()
        self.assignment = uuid4()
        self.evidence = uuid4()
        self.db = MagicMock()
        self.state = {
            "worker_id": self.worker,
            "user_message": "Mujhe task ka next step batao",
            "intent": SupervisorIntent.UNKNOWN,
            "agents_used": [],
            "agent_results": {},
            "requires_clarification": False,
            "requires_supervisor_review": False,
        }

    @patch("app.graph.supervisor.WorkerRepository")
    @patch("app.graph.supervisor.propose_supervisor_route")
    def test_invalid_transition_is_blocked(self, route, workers):
        workers.return_value.get_by_id.return_value = object()
        route.return_value = RouteDecision(
            intent=SupervisorIntent.TASK, selected_agent=Specialist.VALIDATION,
            requires_clarification=False,
        )
        result = build_supervisor_graph(self.db).invoke(self.state)
        self.assertTrue(result["requires_clarification"])
        self.assertEqual(result["agents_used"], [])

    @patch("app.graph.supervisor.WorkerRepository")
    @patch("app.graph.supervisor.propose_supervisor_route", side_effect=ValueError)
    def test_routing_failure_does_not_invoke_agents(self, route, workers):
        workers.return_value.get_by_id.return_value = object()
        result = build_supervisor_graph(self.db).invoke(self.state)
        self.assertTrue(result["requires_clarification"])
        self.assertEqual(result["agents_used"], [])

    @patch("app.graph.supervisor.guidance_evidence_gate", return_value=None)
    @patch("app.graph.supervisor.WorkerGuidanceAgent")
    @patch("app.graph.supervisor.TaskUnderstandingAgent")
    @patch("app.graph.supervisor.propose_supervisor_route")
    @patch("app.graph.supervisor.WorkerRepository")
    def test_guidance_after_matching(self, workers, route, task, guidance, gate):
        workers.return_value.get_by_id.return_value = object()
        route.return_value = RouteDecision(
            intent=SupervisorIntent.GUIDANCE, selected_agent=Specialist.TASK,
            requires_clarification=False,
        )
        task.return_value.understand.return_value.model_dump.return_value = {
            "status": "matched", "message": "Task found.", "task": {
                "assignment_id": str(self.assignment), "title": "Inspection",
            },
        }
        guidance.return_value.guide.return_value = {
            "status": "guidance_ready", "message": "Approved next step.",
        }
        result = build_supervisor_graph(self.db).invoke(self.state)
        self.assertEqual(result["agents_used"], [Specialist.TASK, Specialist.GUIDANCE])
        guidance.return_value.guide.assert_called_once_with(
            self.worker, self.assignment, self.state["user_message"]
        )

    @patch("app.graph.supervisor.validate_evidence")
    @patch("app.graph.supervisor.MultimodalEvidenceAgent")
    @patch("app.graph.supervisor.retrieve_evidence")
    @patch("app.graph.supervisor.get_task_details")
    @patch("app.graph.supervisor.propose_supervisor_route")
    @patch("app.graph.supervisor.WorkerRepository")
    def test_processing_requires_validation_and_human_review(
        self, workers, route, task, retrieve, processor, validate
    ):
        workers.return_value.get_by_id.return_value = object()
        route.return_value = RouteDecision(
            intent=SupervisorIntent.EVIDENCE, selected_agent=Specialist.EVIDENCE,
            requires_clarification=False,
        )
        record = MagicMock()
        record.assignment_id = self.assignment
        record.checklist_item_id = None
        record.evidence_type = "audio"
        record.processing_status = "pending"
        record.extracted_information = {"measurements": [{"value": 12}]}
        retrieve.return_value = record
        task.return_value = {"title": "Inspection", "description": "", "checklist": [], "status": "active"}
        processor.return_value.process.return_value = {
            "status": "processed", "processing_status": "processed",
        }
        validate.return_value = {
            "validation_status": "requires_supervisor_review",
            "requires_supervisor_review": True,
        }
        result = build_supervisor_graph(self.db).invoke({**self.state, "evidence_id": self.evidence})
        self.assertTrue(result["requires_supervisor_review"])
        self.assertEqual(result["agents_used"], [Specialist.EVIDENCE, Specialist.VALIDATION])
        validate.assert_called_once_with(
            self.db, self.evidence, self.worker, require_human_review=True, preserve_review=True
        )

    def test_readings_and_uncertainty_require_review(self):
        self.assertTrue(needs_human_review({"measurements": [{"value": 12}]}))
        self.assertTrue(needs_human_review({"uncertainty_notes": ["unclear"]}))
        self.assertFalse(needs_human_review({"measurements": [], "title": "Inspection"}))

    def evidence_flow(self, processing_status, task_status="active", proposed=Specialist.EVIDENCE):
        with ExitStack() as stack:
            mocks = {
                name: stack.enter_context(patch(f"app.graph.supervisor.{name}"))
                for name in ("WorkerRepository", "propose_supervisor_route", "retrieve_evidence",
                             "get_task_details", "MultimodalEvidenceAgent", "validate_evidence")
            }
            mocks["WorkerRepository"].return_value.get_by_id.return_value = object()
            mocks["propose_supervisor_route"].return_value = RouteDecision(
                intent=SupervisorIntent.EVIDENCE, selected_agent=proposed,
                requires_clarification=False,
            )
            mocks["retrieve_evidence"].return_value = SimpleNamespace(
                assignment_id=self.assignment, checklist_item_id=None, evidence_type="audio",
                processing_status=processing_status, extracted_information={},
            )
            mocks["get_task_details"].return_value = {
                "status": task_status, "title": "Inspection", "description": "", "checklist": [],
            }
            mocks["MultimodalEvidenceAgent"].return_value.process.return_value = {
                "status": "processed", "processing_status": "processed",
            }
            mocks["validate_evidence"].return_value = {
                "validation_status": "accepted", "requires_supervisor_review": False,
            }
            result = build_supervisor_graph(self.db).invoke({**self.state, "evidence_id": self.evidence})
            return result, mocks

    def test_closed_tasks_block_pending_and_processed_evidence(self):
        for task_status in ("submitted", "completed"):
            for status in ("pending", "processed"):
                with self.subTest(task=task_status, evidence=status):
                    result, mocks = self.evidence_flow(status, task_status)
                    self.assertTrue(result["requires_supervisor_review"])
                    self.assertEqual(result["agents_used"], [])
                    mocks["MultimodalEvidenceAgent"].assert_not_called()
                    mocks["validate_evidence"].assert_not_called()

    def test_pending_routes_to_processing_even_if_validation_proposed(self):
        result, mocks = self.evidence_flow("pending", proposed=Specialist.VALIDATION)
        self.assertEqual(result["agents_used"], [Specialist.EVIDENCE, Specialist.VALIDATION])
        mocks["MultimodalEvidenceAgent"].assert_called_once()

    def test_processed_routes_to_validation_even_if_processing_proposed(self):
        result, mocks = self.evidence_flow("processed")
        self.assertEqual(result["agents_used"], [Specialist.VALIDATION])
        mocks["MultimodalEvidenceAgent"].assert_not_called()
        mocks["validate_evidence"].assert_called_once()

    def test_processing_failed_and_unknown_statuses_stop(self):
        for status in ("processing", "failed", "unexpected", None):
            with self.subTest(status=status):
                result, mocks = self.evidence_flow(status)
                self.assertTrue(result["requires_clarification"])
                self.assertEqual(result["agents_used"], [])
                mocks["MultimodalEvidenceAgent"].assert_not_called()
                mocks["validate_evidence"].assert_not_called()

    @patch("app.graph.supervisor.guidance_evidence_gate", return_value="review")
    @patch("app.graph.supervisor.TaskUnderstandingAgent")
    @patch("app.graph.supervisor.propose_supervisor_route")
    @patch("app.graph.supervisor.WorkerRepository")
    def test_task_identification_does_not_gate(self, workers, route, task, gate):
        workers.return_value.get_by_id.return_value = object()
        route.return_value = RouteDecision(
            intent=SupervisorIntent.TASK, selected_agent=Specialist.TASK,
            requires_clarification=False,
        )
        task.return_value.understand.return_value.model_dump.return_value = {
            "status": "matched", "message": "Found.", "task": {
                "assignment_id": str(self.assignment), "title": "Inspection",
            },
        }
        result = build_supervisor_graph(self.db).invoke(self.state)
        self.assertEqual(result["agents_used"], [Specialist.TASK])
        self.assertIn("Inspection", result["final_response"])
        gate.assert_not_called()

    @patch("app.graph.supervisor.get_task_details")
    @patch("app.graph.supervisor.guidance_evidence_gate", return_value="review")
    @patch("app.graph.supervisor.WorkerGuidanceAgent")
    @patch("app.graph.supervisor.propose_supervisor_route")
    @patch("app.graph.supervisor.WorkerRepository")
    def test_guidance_blocked_by_unresolved_evidence(self, workers, route, guide, gate, task):
        workers.return_value.get_by_id.return_value = object()
        task.return_value = {"title": "Inspection"}
        route.return_value = RouteDecision(
            intent=SupervisorIntent.GUIDANCE, selected_agent=Specialist.GUIDANCE,
            requires_clarification=False,
        )
        result = build_supervisor_graph(self.db).invoke({**self.state, "assignment_id": self.assignment})
        self.assertTrue(result["requires_supervisor_review"])
        guide.assert_not_called()

    def gate_result(self, records, validations):
        self.db.query.return_value.filter.return_value.order_by.return_value.all.return_value = validations
        with patch("app.services.supervisor_safety.retrieve_task_evidence", return_value=records):
            return guidance_evidence_gate(self.db, self.worker, self.assignment)

    def record(self, item=None, information=None):
        return SimpleNamespace(
            id=uuid4(), checklist_item_id=item, processing_status="processed",
            created_at=datetime.now(timezone.utc), extracted_information=information or {}, lifecycle_status="current",
        )

    def validation(self, record, status="accepted", confirmation=False, review=False):
        return SimpleNamespace(evidence_id=record.id, validation_status=status, created_at=record.created_at,
                               requires_worker_confirmation=confirmation,
                               requires_supervisor_review=review)

    def test_unlinked_evidence_cannot_bypass_gate(self):
        record = self.record()
        self.assertEqual(self.gate_result([record], [self.validation(record)]), "clarification")
        self.assertIsNone(self.gate_result([], []))

    def test_missing_validation_and_confirmation_block(self):
        record = self.record(uuid4())
        self.assertEqual(self.gate_result([record], []), "clarification")
        self.assertEqual(self.gate_result([record], [self.validation(record, confirmation=True)]),
                         "clarification")

    def test_acceptance_cannot_clear_human_review(self):
        item = uuid4()
        old = self.record(item, {"measurements": [{"value": 12}]})
        new = self.record(item)
        self.assertEqual(self.gate_result([old, new], [self.validation(new), self.validation(old)]), "review")
        old.extracted_information = {}
        self.assertEqual(self.gate_result([old, new], [
            self.validation(new), self.validation(old, "requires_supervisor_review"),
        ]), "review")
        self.assertEqual(self.gate_result([new], [
            self.validation(new), self.validation(new, review=True),
        ]), "review")

    def test_latest_linked_submission_controls_non_review_validation(self):
        item = uuid4()
        old, new = self.record(item), self.record(item)
        self.assertIsNone(self.gate_result([old, new], [
            self.validation(new), self.validation(old, "needs_more_evidence"),
        ]))

    @patch("app.services.validation.ValidationAgent")
    @patch("app.services.validation.get_task_details")
    @patch("app.services.validation.lock_evidence_task")
    @patch("app.services.validation.retrieve_evidence")
    def test_revalidation_preserves_prior_review(self, retrieve, lock, task, agent):
        retrieve.return_value = SimpleNamespace(
            id=self.evidence, assignment_id=self.assignment, checklist_item_id=None,
            task_instance_id=uuid4(),
            processing_status="processed", extracted_information={"observation": "visible"},
            evidence_type="image", confidence=0.9, quality_flags=None,
            superseded_at=None, replaces_evidence_id=None,
        )
        task.return_value = {"checklist": []}
        self.db.query.return_value.filter.return_value.all.return_value = []
        self.db.query.return_value.filter.return_value.first.return_value = object()
        self.db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None
        agent.return_value.validate.return_value = {
            "validation_status": "accepted", "checks_passed": [], "issues": [],
            "requires_worker_confirmation": False, "requires_supervisor_review": False,
        }
        result = validate_evidence(self.db, self.evidence, self.worker, preserve_review=True)
        self.assertEqual(result["validation_status"], "requires_supervisor_review")
        self.assertTrue(result["requires_supervisor_review"])

    @patch("app.graph.supervisor.task_report")
    @patch("app.graph.supervisor.get_task_details")
    @patch("app.graph.supervisor.propose_supervisor_route")
    @patch("app.graph.supervisor.WorkerRepository")
    def test_report_is_read_only(self, workers, route, task, report):
        workers.return_value.get_by_id.return_value = object()
        task.return_value = {"title": "Inspection"}
        route.return_value = RouteDecision(
            intent=SupervisorIntent.REPORT, selected_agent=None, requires_clarification=False,
        )
        report.return_value = SimpleNamespace(
            title="Inspection", completed_items=1, total_items=2, status="in_progress",
            blockers=[], requires_supervisor_review=False, can_submit=False, next_item_id=None,
        )
        result = build_supervisor_graph(self.db).invoke({**self.state, "assignment_id": self.assignment})
        report.assert_called_once_with(self.db, self.worker, self.assignment)
        self.assertEqual(result["agents_used"], [])
        self.assertIn("1 of 2", result["final_response"])


if __name__ == "__main__":
    unittest.main()
