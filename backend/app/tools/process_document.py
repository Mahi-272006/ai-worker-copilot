
import logging
from pathlib import Path

import pymupdf

logger = logging.getLogger(__name__)

MAX_DOCUMENT_SIZE = 20 * 1024 * 1024  # 20 MB
MAX_PDF_PAGES = 30
MAX_TEXT_LENGTH = 100_000
MAX_PAGE_TEXT_LENGTH = 15_000

SUPPORTED_EXTENSIONS = {".pdf", ".txt"}


def process_document(document_path: str) -> dict:
    """
    Validate and process a PDF or TXT document.

    PDF:
        Extract text page by page.
        Detect scanned PDFs.
        Render scanned pages as images for OCR/AI processing.

    TXT:
        Read and validate text content.

    This function does not extract or interpret inspection fields.
    That is handled by extract_fields.py.
    """

    path = Path(document_path)

    # STEP 1: Check file existence.
    if not path.is_file():
        return {
            "status": "failed",
            "error": "Document file could not be found."
        }

    # STEP 2: Check supported extension.
    extension = path.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        return {
            "status": "unsupported",
            "error": "Only PDF and TXT documents are supported."
        }

    # STEP 3: Check file size.
    file_size = path.stat().st_size

    if file_size == 0:
        return {
            "status": "failed",
            "error": "Document is empty."
        }

    if file_size > MAX_DOCUMENT_SIZE:
        return {
            "status": "failed",
            "error": "Document exceeds the 20 MB size limit."
        }

    # STEP 4: Process TXT documents.
    if extension == ".txt":
        return process_text_file(path, file_size)

    # STEP 5: Process PDF documents.
    return process_pdf_file(path, file_size)


def process_text_file(path: Path, file_size: int) -> dict:
    """Read and validate a plain text document."""

    try:
        raw_bytes = path.read_bytes()

        # Reject binary or invalid UTF-8 content.
        text = raw_bytes.decode("utf-8-sig")

        text = text.strip()

        if not text:
            return {
                "status": "failed",
                "error": "The text document contains no readable content."
            }

        truncated = len(text) > MAX_TEXT_LENGTH
        text = text[:MAX_TEXT_LENGTH]

        return {
            "status": "success",
            "document_type": "text",
            "file_name": path.name,
            "file_size": file_size,
            "page_count": 1,
            "extracted_text": text,
            "pages": [
                {
                    "page_number": 1,
                    "text": text
                }
            ],
            "requires_ocr": False,
            "truncated": truncated,
            "warnings": (
                ["Document text was truncated because it exceeded the processing limit."]
                if truncated else []
            )
        }

    except UnicodeDecodeError:
        return {
            "status": "failed",
            "error": "The text document is not valid UTF-8 text."
        }

    except OSError:
        logger.exception("Could not read text document.")

        return {
            "status": "failed",
            "error": "Could not read the text document."
        }



def process_pdf_file(path: Path, file_size: int) -> dict:
    try:
        rendered_pages = []
        pages = []
        extracted_text_parts = []
        text_pages = 0
        scanned_pages = 0
        total_text_length = 0
        truncated = False

        with pymupdf.open(path) as document:
            if document.is_encrypted:
                return {
                    "status": "failed",
                    "error": "Encrypted PDFs are not supported."
                }

            page_count = len(document)

            if page_count == 0:
                return {
                    "status": "failed",
                    "error": "PDF contains no pages."
                }

            if page_count > MAX_PDF_PAGES:
                return {
                    "status": "failed",
                    "error": f"PDF exceeds the {MAX_PDF_PAGES}-page limit."
                }

            for page_index, page in enumerate(document):
                page_number = page_index + 1

                page_text = page.get_text("text").strip()

                # Pages with little or no extractable text
                # are treated as possible scanned pages.
                needs_ocr = len(page_text) < 30

                if needs_ocr:
                    scanned_pages += 1

                    pixmap = page.get_pixmap(
                        matrix=pymupdf.Matrix(1.5, 1.5),
                        colorspace=pymupdf.csRGB,
                        alpha=False
                    )

                    rendered_pages.append({
                        "page_number": page_number,
                        "image_bytes": pixmap.tobytes("png"),
                        "width": pixmap.width,
                        "height": pixmap.height
                    })

                else:
                    text_pages += 1

                # Preserve any text already extracted.
                if page_text:
                    remaining = MAX_PAGE_TEXT_LENGTH

                    if len(page_text) > remaining:
                        page_text = page_text[:remaining]
                        truncated = True

                    remaining_total = MAX_TEXT_LENGTH - total_text_length

                    if remaining_total <= 0:
                        truncated = True
                        page_text = ""
                    elif len(page_text) > remaining_total:
                        page_text = page_text[:remaining_total]
                        truncated = True

                    if page_text:
                        pages.append({
                            "page_number": page_number,
                            "text": page_text
                        })

                        extracted_text_parts.append(
                            f"[Page {page_number}]\n{page_text}"
                        )

                        total_text_length += len(page_text)

        return {
            "status": "success",
            "document_type": "pdf",
            "file_name": path.name,
            "file_size": file_size,
            "page_count": page_count,
            "text_pages": text_pages,
            "scanned_pages": scanned_pages,
            "extracted_text": "\n\n".join(extracted_text_parts),
            "pages": pages,
            "rendered_pages": rendered_pages,
            "requires_ocr": len(rendered_pages) > 0,
            "truncated": truncated,
            "warnings": (
                ["Some pages require OCR."]
                if rendered_pages else []
            )
        }

    except Exception:
        logger.exception("PDF processing failed")

        return {
            "status": "failed",
            "error": "Unable to process PDF document."
        }
