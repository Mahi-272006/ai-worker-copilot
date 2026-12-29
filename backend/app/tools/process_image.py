import io
import logging
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError


logger = logging.getLogger(__name__)

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_IMAGE_PIXELS = 40_000_000


def process_image(image_path: str) -> dict:
    """
    Validate and prepare an uploaded image for further processing.

    Returns normalized image bytes and a PIL image for quality checks.
    """

    path = Path(image_path)

    if not path.exists() or not path.is_file():
        return {
            "status": "failed",
            "error": "Image file does not exist."
        }

    try:
        # First verify that the file is a readable image.
        with Image.open(path) as image:
            image_format = image.format

            if image_format not in ALLOWED_FORMATS:
                return {
                    "status": "failed",
                    "error": "Unsupported image format. Use JPEG, PNG or WEBP."
                }

            width, height = image.size

            if width <= 0 or height <= 0:
                return {
                    "status": "failed",
                    "error": "Invalid image dimensions."
                }

            if width * height > MAX_IMAGE_PIXELS:
                return {
                    "status": "failed",
                    "error": "Image dimensions are too large to process safely."
                }

            image.verify()

        # Reopen after verify() and correct EXIF orientation.
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image)
            image = image.convert("RGB")

            prepared_image = image.copy()

        # Convert to standard JPEG bytes for Gemini.
        buffer = io.BytesIO()

        prepared_image.save(
            buffer,
            format="JPEG",
            quality=95
        )

        image_bytes = buffer.getvalue()

        return {
            "status": "success",
            "image": prepared_image,
            "image_bytes": image_bytes,
            "mime_type": "image/jpeg",
            "original_format": image_format,
            "width": prepared_image.width,
            "height": prepared_image.height,
            "file_size_bytes": path.stat().st_size
        }

    except (UnidentifiedImageError, OSError, ValueError):
        logger.exception("Could not process uploaded image.")

        return {
            "status": "failed",
            "error": "The uploaded file is damaged or cannot be read as an image."
        }

    except Exception:
        logger.exception("Unexpected image processing error.")

        return {
            "status": "failed",
            "error": "Unexpected error while processing the image."
        }