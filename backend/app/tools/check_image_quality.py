import logging

import numpy as np
from PIL import Image, ImageFilter


logger = logging.getLogger(__name__)

MIN_IMAGE_WIDTH = 480
MIN_IMAGE_HEIGHT = 480

MIN_BRIGHTNESS = 40
MAX_BRIGHTNESS = 220

MIN_CONTRAST = 20
MIN_EDGE_VARIANCE = 10


def check_image_quality(image: Image.Image) -> dict:
    """
    Check basic technical quality indicators of an image.

    These are heuristic checks, not guarantees that an image
    is suitable for inspection.
    """

    try:
        image = image.convert("RGB")

        width, height = image.size

        flags = []
        warnings = []

        # 1. Resolution check
        if width < MIN_IMAGE_WIDTH or height < MIN_IMAGE_HEIGHT:
            flags.append("low_resolution")

        # Resize for consistent and efficient analysis.
        analysis_image = image.copy()
        analysis_image.thumbnail((512, 512))

        grayscale = analysis_image.convert("L")
        pixels = np.asarray(grayscale, dtype=np.float32)

        # 2. Brightness check
        brightness = float(np.mean(pixels))

        if brightness < MIN_BRIGHTNESS:
            flags.append("image_too_dark")

        elif brightness > MAX_BRIGHTNESS:
            flags.append("image_too_bright")

        # 3. Contrast check
        contrast = float(np.std(pixels))

        if contrast < MIN_CONTRAST:
            warnings.append("low_contrast")

        # 4. Possible blur / low-detail check
        edges = grayscale.filter(ImageFilter.FIND_EDGES)
        edge_pixels = np.asarray(edges, dtype=np.float32)

        edge_variance = float(np.var(edge_pixels))

        if edge_variance < MIN_EDGE_VARIANCE:
            warnings.append("possible_blur_or_low_detail")

        # A basic technical rejection is made only for severe problems.
        # Blur and low contrast remain warnings because these simple
        # measurements cannot reliably distinguish all image types.
        usable = len(flags) == 0

        if not usable:
            quality_status = "needs_retake"

        elif warnings:
            quality_status = "usable_with_warnings"

        else:
            quality_status = "good"

        return {
            "status": "success",
            "usable": usable,
            "quality_status": quality_status,
            "width": width,
            "height": height,
            "brightness": round(brightness, 2),
            "contrast": round(contrast, 2),
            "edge_variance": round(edge_variance, 2),
            "quality_flags": flags,
            "warnings": warnings
        }

    except Exception:
        logger.exception("Image quality assessment failed.")

        return {
            "status": "failed",
            "usable": False,
            "quality_status": "assessment_failed",
            "quality_flags": ["quality_assessment_failed"],
            "warnings": []
        }