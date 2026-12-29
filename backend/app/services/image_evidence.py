
from app.tools.process_image import process_image
from app.tools.check_image_quality import check_image_quality
from app.tools.extract_visual_observations import (
    extract_visual_observations
)


def analyze_uploaded_image(
    image_path: str,
    expected_component: str,
    task_context: str = ""
) -> dict:

    # Step 1: Validate and prepare image.
    processed = process_image(image_path)

    if processed["status"] != "success":
        return processed

    # Step 2: Check technical image quality.
    quality = check_image_quality(processed["image"])

    if quality["status"] != "success":
        return {
            "status": "failed",
            "error": "Could not assess image quality.",
            "quality": quality,
            "visual_analysis": None
        }

    # Step 3: Assess suitability and extract observations.
    observations = extract_visual_observations(
        image_bytes=processed["image_bytes"],
        expected_component=expected_component,
        task_context=task_context,
        quality_result=quality
    )

    return {
        "status": observations["status"],
        "image_metadata": {
            "width": processed["width"],
            "height": processed["height"],
            "format": processed["original_format"]
        },
        "quality": quality,
        "visual_analysis": observations
    }
