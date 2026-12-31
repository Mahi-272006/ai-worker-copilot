
from uuid import UUID

from sqlalchemy.orm import Session

from app.tools.task_eligibility import check_task_eligibility
from app.tools.next_step import get_next_step
from app.tools.step_instructions import get_step_instructions
from app.tools.task_details import get_task_details, task_prompt_context

from app.services.gemini import generate_worker_response


def guide_worker(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
    user_message: str,
) -> dict:

    # 1. Verify worker eligibility.
    eligibility = check_task_eligibility(
        db=db,
        worker_id=worker_id,
        assignment_id=assignment_id,
    )

    if not eligibility["eligible"]:
        return {
            "status": "ineligible",
            "message": eligibility["reason"],
            "step": None,
        }

    task = get_task_details(db, worker_id, assignment_id)
    if task is None:
        return {"status": "not_found", "message": "The assigned task could not be found.", "step": None}

    # 2. Find the next pending checklist item.
    next_step_result = get_next_step(
        db=db,
        worker_id=worker_id,
        assignment_id=assignment_id,
    )

    if next_step_result["status"] != "next_step_found":
        return {
            "status": next_step_result["status"],
            "message": next_step_result["message"],
            "step": None,
        }

    next_step = next_step_result["next_step"]

    # 3. Retrieve approved instructions.
    instructions_result = get_step_instructions(
        db=db,
        worker_id=worker_id,
        assignment_id=assignment_id,
        item_id=next_step["id"],
    )

    if instructions_result["status"] != "instructions_found":
        return {
            "status": instructions_result["status"],
            "message": instructions_result.get(
                "message",
                "Could not retrieve the step instructions.",
            ),
            "step": None,
        }

    # 4. Prepare verified guidance context.
    guidance = {
        "status": "guidance_ready",
        "task_title": next_step_result["task_title"],
        "step": instructions_result,
        "task_context": task_prompt_context(task),
    }

    # 5. Ask Gemini to explain the approved instructions.
    ai_message = generate_worker_response(
        user_message=user_message,
        guidance=guidance,
    )

    # 6. Return both structured data and AI response.
    return {
        "status": "guidance_ready",
        "task_title": next_step_result["task_title"],
        "step": instructions_result,
        "message": ai_message,
    }
