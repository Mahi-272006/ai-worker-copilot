
import logging
from pathlib import Path

from app.tools.process_document import process_document
from app.tools.ocr_document_pages import ocr_document_pages
from app.tools.extract_fields import extract_fields


logger = logging.getLogger(__name__)


def analyze_uploaded_document(
    document_path: str,
    task_context: str = ""
) -> dict:
    """
    Process an uploaded PDF/TXT document.

    1. Extract normal text using PyMuPDF/Python.
    2. Perform OCR on scanned PDF pages.
    3. Combine text while preserving page numbers.
    4. Extract structured inspection fields using Gemini.
    """

    document_result = process_document(document_path)

    if document_result.get("status") != "success":
        return {
            "status": "failed",
            "error": document_result.get(
                "error",
                "Document processing failed."
            ),
            "document": document_result
        }

    # Preserve text extracted directly from the document.
    combined_pages = {}

    for page in document_result.get("pages", []):
        page_number = page.get("page_number")
        page_text = page.get("text", "")

        if page_number is not None and page_text.strip():
            combined_pages[page_number] = page_text.strip()

    # Run OCR only when scanned pages were detected.
    rendered_pages = document_result.get(
        "rendered_pages", []
    )

    ocr_result = {
        "status": "success",
        "pages": [],
        "warnings": []
    }

    if rendered_pages:
        ocr_result = ocr_document_pages(rendered_pages)

        if ocr_result.get("status") != "success":
            return {
                "status": "failed",
                "error": "OCR processing failed.",
                "document": document_result,
                "ocr": ocr_result
            }

        expected = {page["page_number"] for page in rendered_pages}
        pages = ocr_result.get("pages", [])
        numbers = [page.get("page_number") for page in pages if isinstance(page, dict)]
        if (len(numbers) != len(expected) or set(numbers) != expected
                or any(not isinstance(page.get("extracted_text"), str)
                       or not page["extracted_text"].strip() for page in pages)):
            return {"status": "failed", "error": "OCR did not return readable text for every page.",
                    "document": document_result, "ocr": ocr_result}

        for page in ocr_result.get("pages", []):
            page_number = page["page_number"]
            ocr_text = page.get("extracted_text", "").strip()

            # A scanned page may also contain a small amount
            # of digitally extractable text. Preserve both.
            existing_text = combined_pages.get(
                page_number, ""
            )

            if ocr_text:
                combined_pages[page_number] = (
                    f"{existing_text}\n{ocr_text}"
                    if existing_text else ocr_text
                )

    # Keep pages in their original PDF order.
    ordered_pages = [
        {
            "page_number": page_number,
            "text": combined_pages[page_number]
        }
        for page_number in sorted(combined_pages)
    ]

    combined_text = "\n\n".join(
        f"[Page {page['page_number']}]\n{page['text']}"
        for page in ordered_pages
    )

    if not combined_text.strip():
        return {
            "status": "uncertain",
            "error": "No readable text could be extracted.",
            "document": document_result,
            "ocr": ocr_result,
            "pages": ordered_pages,
            "extraction": None
        }

    # Extract structured fields from combined text.
    extraction_result = extract_fields(
        document_text=combined_text,
        task_context=task_context
    )

    if extraction_result.get("status") == "failed":
        return {
            "status": "failed",
            "error": "Field extraction failed.",
            "document": document_result,
            "ocr": ocr_result,
            "pages": ordered_pages,
            "extraction": extraction_result
        }

    # Gather all warnings without losing their source.
    warnings = []

    warnings.extend(
        warning for warning in document_result.get("warnings", [])
        if not (rendered_pages and warning == "Some pages require OCR.")
    )

    warnings.extend(
        ocr_result.get("warnings", [])
    )
    if any(page.get("uncertain_text") or page.get("readability") in {"partial", "poor"}
           for page in ocr_result.get("pages", [])):
        warnings.append("OCR contains uncertain or unreadable text.")

    return {
        "status": extraction_result.get(
            "status", "uncertain"
        ),
        "document": {
            "file_name": document_result.get("file_name"),
            "document_type": document_result.get(
                "document_type"
            ),
            "file_size": document_result.get("file_size"),
            "page_count": document_result.get("page_count"),
            "text_pages": document_result.get("text_pages"),
            "scanned_pages": document_result.get("scanned_pages"),
            "truncated": document_result.get("truncated", False)
        },
        "pages": ordered_pages,
        "ocr": {
            "status": ocr_result.get("status"),
            "pages": ocr_result.get("pages", []),
            "warnings": ocr_result.get("warnings", [])
        },
        "extraction": extraction_result,
        "warnings": warnings
    }
