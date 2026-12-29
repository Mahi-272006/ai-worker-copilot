
import os
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile, HTTPException


# backend/uploads/evidence/
BASE_DIR = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = BASE_DIR / "uploads" / "evidence"

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB

ALLOWED_TYPES = {
    "audio": {
        "audio/wav",
        "audio/mpeg",
        "audio/mp4",
        "audio/webm",
        "audio/ogg",
    },
    "image": {
        "image/jpeg",
        "image/png",
        "image/webp",
    },
    "document": {
        "application/pdf",
        "text/plain",
    },
}


def save_evidence_file(
    file: UploadFile,
    evidence_type: str,
) -> dict:

    if evidence_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Unsupported evidence type.",
        )

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is required.",
        )

    if file.content_type not in ALLOWED_TYPES[evidence_type]:
        raise HTTPException(
            status_code=400,
            detail="File format is not allowed.",
        )

    EVIDENCE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    extension = Path(file.filename).suffix.lower()

    unique_filename = f"{uuid4().hex}{extension}"

    destination = EVIDENCE_DIR / unique_filename

    file_size = 0

    try:
        with destination.open("wb") as output:

            while True:
                chunk = file.file.read(1024 * 1024)

                if not chunk:
                    break

                file_size += len(chunk)

                if file_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="File exceeds the 20 MB limit.",
                    )

                output.write(chunk)

    except Exception:
        destination.unlink(missing_ok=True)
        raise

    return {
        "original_filename": file.filename,
        "storage_path": str(destination),
        "mime_type": file.content_type,
        "file_size": file_size,
    }


def delete_evidence_file(storage_path: str) -> None:

    path = Path(storage_path).resolve()

    try:
        path.relative_to(EVIDENCE_DIR.resolve())
    except ValueError:
        raise ValueError("Invalid evidence storage path.")

    if path.exists():
        path.unlink()
