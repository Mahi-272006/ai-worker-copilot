
import logging
from functools import lru_cache

from google import genai
from google.genai import types

from app.core.config import get_settings


logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_gemini_client():
    settings = get_settings()
    return genai.Client(api_key=settings.gemini_api_key)


def generate_worker_response(
    user_message: str,
    guidance: dict,
) -> str:

    settings = get_settings()

    if guidance.get("status") != "guidance_ready":
        return guidance.get(
            "message",
            "I could not retrieve your next task instruction."
        )

    step = guidance["step"]

    task_title = guidance["task_title"]
    step_title = step["step_title"]
    instructions = step["instructions"]

    # Always prepare a deterministic fallback.
    fallback_message = (
        f"Your next step is: {step_title}. "
        f"Instructions: {instructions}"
    )

    prompt = f"""
Worker's message:
{user_message}

Verified task information:
Task: {task_title}
Current checklist step: {step_title}
Approved instructions: {instructions}
Checklist status: {step["step_status"]}

Respond directly to the worker in the language they used.

Your responsibilities:
1. Understand what the worker is asking.
2. Explain the current checklist step in simple language.
3. Be polite, concise and practical.
4. Preserve the meaning of the approved instructions.
5. If the worker asks something unrelated to this step,
   explain what assistance you can provide.

Strict restrictions:
- Use only the verified task information above.
- Never invent safety procedures or technical instructions.
- Never claim that an action has been completed.
- Never change checklist status or task status.
- If the worker asks for information not present in the
  approved instructions, tell them to contact their supervisor.
- Do not guess measurements, equipment conditions or results.
"""

    try:
        client = get_gemini_client()

        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.2,
                system_instruction=(
                    "You are a frontline worker guidance assistant. "
                    "Explain verified, approved task instructions clearly. "
                    "Never invent safety or technical procedures."
                ),
            ),
        )

        if response.text:
            return response.text.strip()

        logger.warning("Gemini returned an empty response.")
        return fallback_message

    except Exception:
        logger.exception(
            "Gemini response generation failed. Using deterministic fallback."
        )
        return fallback_message
