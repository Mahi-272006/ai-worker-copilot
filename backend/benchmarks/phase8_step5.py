"""Bounded local API benchmark. Run with --postgres after reviewing its fixture scope."""
import argparse
import io
import json
import math
import os
import statistics
import tempfile
import threading
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from fastapi.testclient import TestClient
from sqlalchemy import delete, event, select, text
from app.db.session import SessionLocal, engine
from app.main import app
from app.models import (Worker, TaskTemplate, TaskAssignment, TaskInstance, ChecklistItem,
                        TaskChecklistProgress, Evidence, EvidenceValidation, EvidenceClarification)
from app.services.gemini_reliability import GeminiRequestError


def percentile(values, fraction):
    return sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)]


def working_set_mib():
    """Current process working set on Windows, peak RSS on Unix."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return round(counters.WorkingSetSize / 1048576, 2)
        return None
    import resource
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2)


class Measurements:
    def __init__(self):
        self.lock = threading.Lock()
        self.clear()

    def clear(self):
        self.sql_count = 0
        self.sql_ms = 0.0
        self.ai_count = 0
        self.ai_ms = 0.0
        self.checkout_peak = 0
        self.checked_out = 0

    def before(self, conn, cursor, statement, parameters, context, executemany):
        context._bench_start = time.perf_counter()

    def after(self, conn, cursor, statement, parameters, context, executemany):
        with self.lock:
            self.sql_count += 1
            self.sql_ms += (time.perf_counter() - context._bench_start) * 1000

    def checkout(self, *args):
        with self.lock:
            self.checked_out += 1
            self.checkout_peak = max(self.checkout_peak, self.checked_out)

    def checkin(self, *args):
        with self.lock:
            self.checked_out -= 1

    def ai(self, **kwargs):
        start = time.perf_counter()
        try:
            config = kwargs.get("config")
            if getattr(config, "response_schema", None):
                payload = {"intent": "guidance", "selected_agent": "worker_guidance",
                           "requires_clarification": False}
                return SimpleNamespace(text=json.dumps(payload))
            return SimpleNamespace(text="Your next step is the listed inspection.")
        finally:
            with self.lock:
                self.ai_count += 1
                self.ai_ms += (time.perf_counter() - start) * 1000


def seed():
    assert engine.dialect.name == "postgresql"
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "b72e6a14c903"
        workers = [Worker(employee_id=f"bench-{uuid4().hex}", name="Phase8 benchmark",
                          role="Test", region="Test") for _ in range(40)]
        templates, assignments, instances, items = [], [], [], []
        for slot in range(4):
            template = TaskTemplate(version=1, title=f"Benchmark inspection {slot}")
            item = ChecklistItem(position=0, title="Inspection", instructions="Record the inspection.",
                                 requires_evidence=False)
            template.items = [item]
            templates.append(template)
            items.append(item)
        for worker in workers:
            group = []
            for template in templates:
                assignment = TaskAssignment(worker=worker, template=template, assigned_at=now,
                                            due_at=now, location="Test", priority="Low")
                group.append(assignment)
                instances.append(TaskInstance(assignment=assignment))
            assignments.append(group)
        db.add_all(instances)
        db.flush()
        data = SimpleNamespace(workers=[w.id for w in workers],
            assignments=[[a.id for a in group] for group in assignments],
            instances=[i.id for i in instances], templates=[t.id for t in templates],
            items=[i.id for i in items])
        db.commit()
        return data


def cleanup(data):
    assignment_ids = [a for group in data.assignments for a in group]
    with SessionLocal.begin() as db:
        evidence_ids = list(db.scalars(select(Evidence.id).where(Evidence.assignment_id.in_(assignment_ids))))
        if evidence_ids:
            db.execute(delete(EvidenceClarification).where(EvidenceClarification.evidence_id.in_(evidence_ids)))
            db.execute(delete(EvidenceValidation).where(EvidenceValidation.evidence_id.in_(evidence_ids)))
            db.execute(delete(Evidence).where(Evidence.id.in_(evidence_ids)))
        db.execute(delete(TaskChecklistProgress).where(TaskChecklistProgress.instance_id.in_(data.instances)))
        db.execute(delete(TaskInstance).where(TaskInstance.id.in_(data.instances)))
        db.execute(delete(TaskAssignment).where(TaskAssignment.id.in_(assignment_ids)))
        db.execute(delete(ChecklistItem).where(ChecklistItem.id.in_(data.items)))
        db.execute(delete(TaskTemplate).where(TaskTemplate.id.in_(data.templates)))
        db.execute(delete(Worker).where(Worker.id.in_(data.workers)))


def run_phase(client, meter, name, count, operation):
    meter.clear()
    if tracemalloc.is_tracing():
        tracemalloc.reset_peak()
    start = time.perf_counter()

    def execute(index):
        begin = time.perf_counter()
        try:
            response = operation(index)
            ok = 200 <= response.status_code < 300
            if ok and name == "guidance_mock_ai":
                body = response.json()
                ok = body.get("intent") == "guidance" and "worker_guidance" in body.get("agents_used", [])
        except Exception:
            ok = False
        return (time.perf_counter() - begin) * 1000, ok

    with ThreadPoolExecutor(max_workers=count) as pool:
        results = list(pool.map(execute, range(count)))
    elapsed = time.perf_counter() - start
    times = [r[0] for r in results]
    peak = tracemalloc.get_traced_memory()[1] if tracemalloc.is_tracing() else None
    print(json.dumps({"phase": name, "workers": count, "requests": count,
        "avg_ms": round(statistics.mean(times), 1), "p50_ms": round(percentile(times, .5), 1),
        "p95_ms": round(percentile(times, .95), 1),
        "p99_ms": round(percentile(times, .99), 1) if count >= 100 else None,
        "requests_per_second": round(count / elapsed, 2), "errors": sum(not r[1] for r in results),
        "sql_queries": meter.sql_count, "sql_total_ms": round(meter.sql_ms, 1),
        "mock_ai_calls": meter.ai_count, "mock_ai_total_ms": round(meter.ai_ms, 1),
        "peak_connections": meter.checkout_peak, "python_peak_mib": round(peak / 1048576, 2) if peak else None,
        "process_working_set_mib": working_set_mib()}), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--postgres", action="store_true", help="Allow isolated committed benchmark fixtures")
    parser.add_argument("--summary-only", action="store_true", help="Measure worker summaries only")
    parser.add_argument("--trace-memory", action="store_true", help="Enable costly Python allocation tracing")
    parser.add_argument("--plans", action="store_true", help="Measure read-only PostgreSQL query plans on fixture IDs")
    args = parser.parse_args()
    if not args.postgres:
        parser.error("Pass --postgres to use isolated PostgreSQL fixtures")
    meter = Measurements()
    source = seed()
    if args.plans:
        try:
            with SessionLocal() as db:
                for name, query in (
                    ("worker_assignments", "SELECT id FROM task_assignments WHERE worker_id = :worker"),
                    ("worker_evidence", "SELECT id FROM evidence WHERE worker_id = :worker"),
                    ("assignment_instances", "SELECT id FROM task_instances WHERE assignment_id = :assignment"),
                ):
                    plan = db.execute(text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query),
                        {"worker": source.workers[0], "assignment": source.assignments[0][0]}).scalar_one()[0]
                    print(json.dumps({"query": name, "node": plan["Plan"]["Node Type"],
                        "rows": plan["Plan"]["Actual Rows"], "execution_ms": plan["Execution Time"],
                        "shared_hit_blocks": plan["Plan"].get("Shared Hit Blocks")}))
        finally:
            cleanup(source)
        return
    hooks = [("before_cursor_execute", meter.before), ("after_cursor_execute", meter.after),
             ("checkout", meter.checkout), ("checkin", meter.checkin)]
    for name, hook in hooks:
        event.listen(engine, name, hook)
    if args.trace_memory:
        tracemalloc.start()
    try:
        with tempfile.TemporaryDirectory(prefix="worker-bench-") as directory, \
             patch("app.services.evidence_storage.EVIDENCE_DIR", Path(directory)), \
             patch("app.services.gemini.generate_gemini_content", side_effect=meter.ai), \
             TestClient(app) as client:
            offset = 0
            for count in (5, 10, 25):
                data = SimpleNamespace(workers=source.workers[offset:offset + count],
                    assignments=source.assignments[offset:offset + count],
                    instances=source.instances[offset * 4:(offset + count) * 4], items=source.items)
                run_phase(client, meter, "worker_tasks", count, lambda i: client.get(
                    f"/api/workers/{data.workers[i]}/tasks"))
                if args.summary_only:
                    offset += count
                    continue
                run_phase(client, meter, "report", count, lambda i: client.get(
                    f"/api/tasks/{data.assignments[i][0]}/report", params={"worker_id": str(data.workers[i])}))
                run_phase(client, meter, "guidance_mock_ai", count, lambda i: client.post(
                    "/api/supervisor/chat", json={"worker_id": str(data.workers[i]),
                    "assignment_id": str(data.assignments[i][0]), "user_message": "What is my next step?"}))
                run_phase(client, meter, "upload", count, lambda i: client.post("/api/evidence/upload",
                    data={"worker_id": str(data.workers[i]), "assignment_id": str(data.assignments[i][1]),
                          "task_instance_id": str(data.instances[i * 4 + 1]), "evidence_type": "document",
                          "checklist_item_id": str(data.items[1])},
                    files={"file": ("inspection.txt", b"Benchmark document", "text/plain")}))
                run_phase(client, meter, "progress", count, lambda i: client.post(
                    f"/api/tasks/{data.assignments[i][2]}/checklist/{data.items[2]}/progress",
                    json={"worker_id": str(data.workers[i]), "status": "complete"}))
                run_phase(client, meter, "submit", count, lambda i: client.post(
                    f"/api/tasks/{data.assignments[i][2]}/submit", json={"worker_id": str(data.workers[i])}))
                def mixed(i):
                    if i % 4 == 0:
                        return client.get(f"/api/workers/{data.workers[i]}/tasks")
                    if i % 4 == 1:
                        return client.get(f"/api/tasks/{data.assignments[i][0]}/report",
                                          params={"worker_id": str(data.workers[i])})
                    if i % 4 == 2:
                        return client.post("/api/supervisor/chat", json={"worker_id": str(data.workers[i]),
                            "assignment_id": str(data.assignments[i][0]), "user_message": "What is next?"})
                    return client.post(
                        f"/api/tasks/{data.assignments[i][3]}/checklist/{data.items[3]}/progress",
                        json={"worker_id": str(data.workers[i]), "status": "complete"})
                run_phase(client, meter, "mixed", count, mixed)
                offset += count
    finally:
        tracemalloc.stop()
        for name, hook in hooks:
            event.remove(engine, name, hook)
        cleanup(source)


if __name__ == "__main__":
    main()
