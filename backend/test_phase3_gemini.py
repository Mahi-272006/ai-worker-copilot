
from uuid import uuid4

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Worker, TaskAssignment
from app.agents.worker_guidance import WorkerGuidanceAgent


db = SessionLocal()

try:
    # Retrieve our seeded worker.
    worker = db.scalar(
        select(Worker).where(
            Worker.employee_id == "FT-3187"
        )
    )

    if worker is None:
        raise Exception("Test worker not found")

    # Retrieve the worker's latest assignment.
    assignment = db.scalar(
        select(TaskAssignment)
        .where(TaskAssignment.worker_id == worker.id)
        .order_by(TaskAssignment.assigned_at.desc())
    )

    if assignment is None:
        raise Exception("No assignment found")

    agent = WorkerGuidanceAgent(db)

    # Test 1: English
    print("\nTEST 1: ENGLISH")
    result = agent.guide(
        worker_id=worker.id,
        assignment_id=assignment.id,
        user_message="What should I do next?"
    )
    print(result)

    # Test 2: Hindi
    print("\nTEST 2: HINDI")
    result = agent.guide(
        worker_id=worker.id,
        assignment_id=assignment.id,
        user_message="मुझे अब क्या करना है?"
    )
    print(result)

    # Test 3: Hinglish
    print("\nTEST 3: HINGLISH")
    result = agent.guide(
        worker_id=worker.id,
        assignment_id=assignment.id,
        user_message="Mujhe ab kya karna hai?"
    )
    print(result)

    # Test 4: Unauthorized worker
    print("\nTEST 4: INVALID WORKER")
    result = agent.guide(
        worker_id=uuid4(),
        assignment_id=assignment.id,
        user_message="What should I do?"
    )
    print(result)

finally:
    db.close()
