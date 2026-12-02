
from pathlib import Path
import time
import json
from uuid import uuid4
from .model_provenance import (CONTRACT_VERSION, pipeline_fingerprints, build_provenance, validate_inspection)

from .combined_detection import detect_combined
from .spatial_analysis import analyze_image_safety_refined
from .visualization import (
    visualize_spatial_refined,
    add_inspection_summary
)


BASE_DIR = Path(__file__).resolve().parent

OUTPUT_DIR = BASE_DIR / "outputs" / "inspections"

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)


_PIPELINE_CODE = pipeline_fingerprints()

# Complete RASD inspection pipeline
def run_inspection(image_path):

    image_path = Path(image_path)

    if not image_path.is_file():

        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    start_time = time.perf_counter()

    # 1. Run both AI models
    combined_results = detect_combined(
        image_path
    )

    provenance = build_provenance(
        combined_results.pop("safety_model_metadata"),
        combined_results.pop("obstacle_model_metadata"),
        _PIPELINE_CODE
    )

    # 2. Perform refined spatial analysis
    inspection_results = analyze_image_safety_refined(
        combined_results
    )

    # 3. Create annotated image
    annotated_image = visualize_spatial_refined(
        image_path,
        inspection_results
    )

    # 4. Add inspection summary
    final_image = add_inspection_summary(
        annotated_image,
        inspection_results
    )

    # 5. Save the final inspection image
    output_filename = (
        f"{image_path.stem}_inspection.jpg"
    )

    output_path = OUTPUT_DIR / output_filename

    final_image.save(
        output_path,
        quality=95
    )

    # 6. Create inspection summary
    objects = inspection_results["safety_analysis"]

    inspection_results["inspection_summary"] = {
        "total_safety_objects": len(objects),

        "total_obstacles": len(
            inspection_results["obstacles"]
        ),

        "potentially_blocked": sum(
            obj["status"] == "Potentially Blocked"
            for obj in objects
        ),

        "requires_review": sum(
            obj["status"] == "Requires Review"
            for obj in objects
        ),

        "no_obstruction_detected": sum(
            obj["status"] == "No Obstruction Detected"
            for obj in objects
        ),

        "total_review_alerts": len(
            inspection_results["review_alerts"]
        )
    }

    inspection_results["annotated_filename"] = (
        output_filename
    )

    inspection_results["total_processing_time"] = round(
        time.perf_counter() - start_time, 3
    )

    # 7. Save structured inspection results
    json_filename = (
        f"{image_path.stem}_inspection.json"
    )

    json_path = OUTPUT_DIR / json_filename

    inspection_results["result_filename"] = (
        json_filename
    )

    inspection_results["contract_version"] = CONTRACT_VERSION
    inspection_results["model_provenance"] = provenance
    validate_inspection(inspection_results, image_path.name)
    temp_path = OUTPUT_DIR / f"{uuid4().hex}.tmp"
    try:
        with temp_path.open("w", encoding="utf-8") as file:
            json.dump(inspection_results, file, indent=4, ensure_ascii=False, allow_nan=False)
        temp_path.replace(json_path)
    finally:
        temp_path.unlink(missing_ok=True)

    # 8. Return results to the platform
    return inspection_results
