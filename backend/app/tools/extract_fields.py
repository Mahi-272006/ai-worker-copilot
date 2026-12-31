
import json
import logging
from typing import Any

from google.genai import types

from app.core.config import get_settings
from app.services.gemini import generate_gemini_content
from app.schemas.gemini_outputs import DocumentOutput


logger = logging.getLogger(__name__)

MAX_PAGES_PER_REQUEST = 5


def _build_extraction_prompt(task_context: str) -> str:
    return f"""
You are a document information extraction assistant
for frontline industrial workers.

TASK CONTEXT:
{task_context or "General equipment inspection."}

Extract relevant information from the supplied document.

IMPORTANT FIELDS TO LOOK FOR:

1. Equipment name and type.
2. Equipment ID or identification number.
3. Inspection date.
4. Inspection location.
5. Measurements and their units.
6. Inspection observations.
7. Defects or abnormalities.
8. Safety instructions.
9. Inspector name, if available.
10. Other information relevant to the inspection task.

STRICT RULES:

- Extract only information actually present in the document.
- Never invent missing values.
- Preserve original measurement values and units.
- Do not convert units.
- Do not assume that a measurement is correct.
- Distinguish between reported observations and actual verified conditions.
- If a field is missing, do not fabricate it.
- If text is unclear, mark it as uncertain.
- Preserve the source page number.
- Provide supporting source text whenever possible.
- Do not interpret a document as proof that equipment is safe.
- Do not treat a reported inspection result as independently verified.

Return ONLY valid JSON in this structure:

{{
    "document_summary": "Short summary of the document",
    "document_type": "inspection_report",
    "extracted_fields": [
        {{
            "field": "equipment_id",
            "value": "TR-204",
            "unit": null,
            "source_page": 1,
            "source_text": "Equipment ID: TR-204",
            "confidence": "high",
            "uncertain": false
        }}
    ],
    "missing_fields": [],
    "uncertainties": [],
    "warnings": []
}}

For confidence, use only:
- high
- medium
- low

If the information is absent, omit the field.
If the document cannot be understood, return empty extracted_fields
and explain the issue in warnings.
"""


def _validate_extraction_result(result: Any) -> dict:
    """Validate Gemini's JSON structure before returning it."""

    if not isinstance(result, dict):
        raise ValueError("Gemini returned an invalid JSON object.")

    fields = result.get("extracted_fields", [])

    if not isinstance(fields, list):
        raise ValueError("Extracted fields must be a list.")

    validated_fields = []

    allowed_confidence = {"high", "medium", "low"}

    for item in fields:

        if not isinstance(item, dict):
            continue

        field_name = item.get("field")
        value = item.get("value")
        confidence = item.get("confidence")

        if not isinstance(field_name, str) or not field_name.strip():
            continue

        if value is None:
            continue

        if confidence not in allowed_confidence:
            confidence = "low"

        source_page = item.get("source_page")

        if (
            not isinstance(source_page, int)
            or isinstance(source_page, bool)
            or source_page < 1
        ):
            source_page = None

        source_text = item.get("source_text")

        if not isinstance(source_text, str):
            source_text = ""

        unit = item.get("unit")

        if not isinstance(unit, str):
            unit = None

        validated_fields.append({
            "field": field_name.strip(),
            "value": value,
            "unit": unit,
            "source_page": source_page,
            "source_text": source_text,
            "confidence": confidence,
            "uncertain": (
                item.get("uncertain") is True
                or confidence == "low"
            )
        })

    return {
        "document_summary": str(
            result.get("document_summary", "")
        ),
        "document_type": str(
            result.get("document_type", "unknown")
        ),
        "extracted_fields": validated_fields,
        "missing_fields": (
            result.get("missing_fields", [])
            if isinstance(result.get("missing_fields"), list)
            else []
        ),
        "uncertainties": (
            result.get("uncertainties", [])
            if isinstance(result.get("uncertainties"), list)
            else []
        ),
        "warnings": (
            result.get("warnings", [])
            if isinstance(result.get("warnings"), list)
            else []
        )
    }


def extract_fields(
    document_text: str = "",
    rendered_pages: list | None = None,
    task_context: str = "",
) -> dict:
    """
    Extract structured inspection information from documents.

    Text-based documents use extracted text.
    Scanned documents use rendered PDF page images.

    A maximum of five scanned pages are sent per request.
    """

    rendered_pages = rendered_pages or []

    if not document_text.strip() and not rendered_pages:
        return {
            "status": "failed",
            "error": "No readable document content was provided."
        }

    try:
        settings = get_settings()

        prompt = _build_extraction_prompt(task_context)

        contents = [prompt]

        if document_text.strip():

            contents.append(
                "DOCUMENT TEXT:\n" + document_text[:100_000]
            )

        if rendered_pages:

            if len(rendered_pages) > MAX_PAGES_PER_REQUEST:
                return {
                    "status": "failed",
                    "error": (
                        "Too many scanned pages were provided "
                        "in one extraction request."
                    )
                }

            for page in rendered_pages:

                image_bytes = page.get("image_bytes")

                if not isinstance(image_bytes, bytes) or not image_bytes:
                    return {
                        "status": "failed",
                        "error": "A scanned page contains invalid image data."
                    }

                page_number = page.get("page_number")

                contents.append(
                    f"SCANNED DOCUMENT PAGE: {page_number}"
                )

                contents.append(
                    types.Part.from_bytes(
                        data=image_bytes,
                        mime_type="image/png"
                    )
                )

        response = generate_gemini_content(
            model=settings.gemini_model,
            output_schema=DocumentOutput,
            contents=contents,
            config=types.GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json"
            )
        )

        if not response.text:
            raise ValueError("Gemini returned an empty response.")

        result = json.loads(response.text)

        validated = _validate_extraction_result(result)

        if not validated["extracted_fields"]:
            status = "uncertain"
        else:
            status = "success"

        return {
            "status": status,
            **validated
        }

    except Exception:
        logger.warning("Gemini document extraction fallback activated")

        return {
            "status": "failed",
            "error": (
                "Could not reliably extract information "
                "from the document."
            ),
            "extracted_fields": []
        }
