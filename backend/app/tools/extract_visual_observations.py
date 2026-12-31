import json
import logging

from google.genai import types

from app.core.config import get_settings
from app.services.gemini import generate_gemini_content
from app.schemas.gemini_outputs import VisualOutput


logger = logging.getLogger(__name__)


def extract_visual_observations(
    image_bytes: bytes,
    expected_component: str,
    task_context: str = "",
    quality_result: dict | None = None
) -> dict:
    """
    Assess image suitability and extract visible observations.

    Extraction is allowed only when Gemini identifies the correct
    component and considers the photograph suitable.
    """

    if not image_bytes:
        return {
            "status": "failed",
            "error": "No image data was provided."
        }

    if not expected_component or not expected_component.strip():
        return {
            "status": "uncertain",
            "image_suitability": "uncertain",
            "component_match": "not_assessed",
            "extraction_allowed": False,
            "visible_observations": [],
            "uncertainties": [
                "The expected component was not provided."
            ],
            "retake_instructions": (
                "The inspection target is missing. "
                "Please ask your supervisor which component to photograph."
            )
        }

    # Do not send technically unusable images for extraction.
    # Quality assessment must exist and must have succeeded.
# Never send an image for extraction if quality is unknown.
    if (
    not isinstance(quality_result, dict)
    or quality_result.get("status") != "success"
    ):
        return {
        "status": "failed",
        "image_suitability": "uncertain",
        "component_match": "not_assessed",
        "extraction_allowed": False,
        "visible_observations": [],
        "visible_text": [],
        "uncertainties": [
            "Image quality was not successfully assessed."
        ],
        "retake_instructions": (
            "The photograph could not be assessed. "
            "Please try uploading it again."
        )
    }


# Reject technically unusable images.
    if quality_result.get("usable") is not True:
        return {
        "status": "needs_retake",
        "image_suitability": "unsuitable",
        "component_match": "not_assessed",
        "extraction_allowed": False,
        "visible_observations": [],
        "visible_text": [],
        "uncertainties": [],
        "quality_flags": quality_result.get("quality_flags", []),
        "retake_instructions": (
            "The photograph has technical quality problems. "
            "Please take another photograph with better lighting "
            "and sufficient detail."
        )
    }

    settings = get_settings()

    prompt = f"""
You are inspecting a photograph submitted by a frontline worker.

EXPECTED COMPONENT:
{expected_component}

TASK CONTEXT:
{task_context or "No additional task context provided."}

BASIC IMAGE QUALITY CHECK:
{json.dumps(quality_result or {}, ensure_ascii=False)}

Your first responsibility is to determine whether this photograph
is suitable for the requested inspection.

ASSESS THESE POINTS:

1. Correct component:
   Does the photograph actually show the expected component?

2. Visibility:
   Is the component sufficiently visible?

3. Camera angle:
   Is the angle useful for inspecting the relevant component?
   Is an important part hidden because of the angle?

4. Clarity:
   Can the relevant details be seen clearly?
   Is the photograph visibly blurry or out of focus?

5. Lighting:
   Is the component sufficiently illuminated?

6. Obstruction:
   Is the component blocked by another object, person, shadow
   or other obstruction?

7. Distance:
   Is the photograph too far away to inspect the component?

IMPORTANT RULES:

- Do not assume that an image contains the expected component.
- If the wrong component is photographed, mark it as wrong_component.
- If the expected component cannot be identified, mark it uncertain.
- Do not claim that hidden parts are visible.
- Do not infer electrical safety or internal equipment conditions.
- Do not claim that equipment is functioning correctly.
- Do not invent measurements, labels or equipment details.
- Report only information actually visible in the photograph.
- If the image is unsuitable, do not extract inspection observations.
- If you are uncertain, do not mark the image as suitable.
- Give the worker a practical instruction for taking a better photo.

Return ONLY valid JSON in this exact structure:

{{
    "image_suitability": "suitable | unsuitable | uncertain",
    "component_match": "match | wrong_component | not_visible | uncertain",
    "photo_issues": [],
    "visible_observations": [],
    "visible_text": [],
    "uncertainties": [],
    "retake_instructions": ""
}}

For image_suitability:
- suitable: Correct component is visible and sufficiently clear.
- unsuitable: Image is clearly wrong, obstructed or unusable.
- uncertain: You cannot confidently determine suitability.

For component_match:
- match: Expected component is identifiable.
- wrong_component: A different component is shown.
- not_visible: Expected component cannot be seen.
- uncertain: You cannot determine whether it matches.

Only report observations if the image is suitable.
"""

    try:

        image_part = types.Part.from_bytes(
            data=image_bytes,
            mime_type="image/jpeg"
        )

        response = generate_gemini_content(
            model=settings.gemini_model,
            output_schema=VisualOutput,
            contents=[prompt, image_part],
            config=types.GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json",
                system_instruction=(
                    "You are a cautious visual evidence assessment assistant. "
                    "Never invent visual observations. "
                    "Never approve an unsuitable or uncertain photograph."
                )
            )
        )

        if not response.text:
            raise ValueError("Gemini returned an empty response.")

        result = json.loads(response.text)

        image_suitability = result.get("image_suitability")
        component_match = result.get("component_match")

        allowed_suitability = {
            "suitable",
            "unsuitable",
            "uncertain"
        }

        allowed_component_matches = {
            "match",
            "wrong_component",
            "not_visible",
            "uncertain"
        }

        if image_suitability not in allowed_suitability:
            raise ValueError("Invalid image suitability result.")

        if component_match not in allowed_component_matches:
            raise ValueError("Invalid component matching result.")

        # Deterministic safety gate.
        extraction_allowed = (
            image_suitability == "suitable"
            and component_match == "match"
        )

        if extraction_allowed:
            status = "success"
        elif image_suitability == "uncertain":
            status = "uncertain"
        else:
            status = "needs_retake"

        observations = result.get("visible_observations", [])
        visible_text = result.get("visible_text", [])

        if not isinstance(observations, list):
            observations = []

        if not isinstance(visible_text, list):
            visible_text = []

        # Never retain extracted observations if the image failed the gate.
        if not extraction_allowed:
            observations = []
            visible_text = []

        return {
            "status": status,
            "image_suitability": image_suitability,
            "component_match": component_match,
            "extraction_allowed": extraction_allowed,
            "photo_issues": result.get("photo_issues", []),
            "visible_observations": observations,
            "visible_text": visible_text,
            "uncertainties": result.get("uncertainties", []),
            "retake_instructions": result.get(
                "retake_instructions", ""
            )
        }

    except Exception:
        logger.warning("Gemini visual extraction fallback activated")

        return {
            "status": "failed",
            "image_suitability": "uncertain",
            "component_match": "uncertain",
            "extraction_allowed": False,
            "visible_observations": [],
            "visible_text": [],
            "uncertainties": [
                "The image could not be reliably analyzed."
            ],
            "retake_instructions": (
                "Image analysis failed. Please try uploading "
                "the photograph again."
            )
        }