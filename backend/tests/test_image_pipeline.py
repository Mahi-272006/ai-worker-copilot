
from pathlib import Path

from app.services.image_evidence import analyze_uploaded_image


IMAGE_DIR = Path(__file__).parent / "sample_images"

TEST_CASES = [
    {
        "name": "CLEAR TRANSFORMER",
        "filename": "clear_transformer.jpg",
    },
    {
        "name": "BLURRY TRANSFORMER",
        "filename": "blurry_transformer.jpg",
    },
    {
        "name": "DARK TRANSFORMER",
        "filename": "dark_transformer.jpg",
    },
    {
        "name": "WRONG COMPONENT",
        "filename": "wrong_component.jpg",
    },
]


def run_tests():

    for test_case in TEST_CASES:

        image_path = IMAGE_DIR / test_case["filename"]

        print("\n" + "=" * 60)
        print(f"TEST: {test_case['name']}")
        print("=" * 60)

        result = analyze_uploaded_image(
            image_path=str(image_path),
            expected_component="electrical transformer",
            task_context=(
                "Inspect the electrical transformer. "
                "Identify only clearly visible external components "
                "and visible damage."
            )
        )

        print("\nOverall status:", result.get("status"))

        if "quality" in result:

            quality = result["quality"]

            print("Quality status:", quality.get("quality_status"))
            print("Usable:", quality.get("usable"))
            print("Quality flags:", quality.get("quality_flags"))
            print("Warnings:", quality.get("warnings"))

        visual = result.get("visual_analysis")

        if visual:

            print("Image suitability:", visual.get("image_suitability"))
            print("Component match:", visual.get("component_match"))
            print("Extraction allowed:", visual.get("extraction_allowed"))
            print(
                "Visible observations:",
                visual.get("visible_observations")
            )
            print("Uncertainties:", visual.get("uncertainties"))
            print("Retake instructions:", visual.get("retake_instructions"))

        if result.get("error"):
            print("Error:", result["error"])


if __name__ == "__main__":
    run_tests()
