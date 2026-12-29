
from pathlib import Path
import json

from app.services.document_evidence import analyze_uploaded_document


DOCUMENT_PATH = Path("tests/sample_documents/sample_ocr_testing.pdf")


def main():
    if not DOCUMENT_PATH.exists():
        print("ERROR: Sample PDF not found:", DOCUMENT_PATH)
        return

    print("\nStarting document evidence pipeline...")
    print("=" * 55)

    result = analyze_uploaded_document(
        document_path=str(DOCUMENT_PATH),
        task_context=(
            "Workplace electrical equipment inspection. "
            "Identify equipment details, inspection measurements, "
            "dates, equipment IDs, safety observations and warnings."
        )
    )

    print("\nPIPELINE STATUS:")
    print(result.get("status"))

    print("\nDOCUMENT INFORMATION:")
    print(json.dumps(
        result.get("document", {}),
        indent=2,
        ensure_ascii=False
    ))

    print("\nOCR RESULTS:")

    ocr = result.get("ocr", {})

    print("OCR status:", ocr.get("status"))

    for page in ocr.get("pages", []):
        print(f"\nPage {page.get('page_number')}:")
        print("Readability:", page.get("readability"))
        print("Extracted text:")
        print(page.get("extracted_text", ""))
        print("Uncertain text:", page.get("uncertain_text", []))

    print("\nCOMBINED DOCUMENT TEXT:")

    for page in result.get("pages", []):
        print(f"\n--- Page {page['page_number']} ---")
        print(page["text"])

    print("\nFIELD EXTRACTION RESULTS:")

    extraction = result.get("extraction")

    if extraction:
        print(json.dumps(
            extraction,
            indent=2,
            ensure_ascii=False
        ))
    else:
        print("No field extraction result.")

    print("\nWARNINGS:")
    print(json.dumps(
        result.get("warnings", []),
        indent=2,
        ensure_ascii=False
    ))

    print("\n" + "=" * 55)
    print("DOCUMENT PIPELINE TEST FINISHED")


if __name__ == "__main__":
    main()
