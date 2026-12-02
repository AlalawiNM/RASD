# RASD - Combined detection
# Runs the safety-object model and the obstacle model on the same image
# and merges their results into one list.

from pathlib import Path
from copy import deepcopy
from .inference import analyze_image
from .obstacle_detection import detect_obstacles
import time


# Convert detections to the team's unified format
def convert_detections(detections):

    converted = []

    for detection in detections:

        x1, y1, x2, y2 = detection["bounding_box"]

        converted.append({
            "detected_class": detection["class_name"],
            "confidence_score": detection["confidence"],
            "bbox_x": x1,
            "bbox_y": y1,
            "bbox_width": x2 - x1,
            "bbox_height": y2 - y1
        })

    return converted


# Calculate Intersection over Union
def calculate_iou(a, b):

    ax1, ay1 = a["bbox_x"], a["bbox_y"]
    ax2 = ax1 + a["bbox_width"]
    ay2 = ay1 + a["bbox_height"]

    bx1, by1 = b["bbox_x"], b["bbox_y"]
    bx2 = bx1 + b["bbox_width"]
    by2 = by1 + b["bbox_height"]

    intersection = (
        max(0, min(ax2, bx2) - max(ax1, bx1)) *
        max(0, min(ay2, by2) - max(ay1, by1))
    )

    area_a = a["bbox_width"] * a["bbox_height"]
    area_b = b["bbox_width"] * b["bbox_height"]

    union = area_a + area_b - intersection

    return intersection / union if union > 0 else 0


# Remove duplicate detections
def remove_duplicates(
    detections,
    threshold=0.80,
    same_class_only=False
):

    kept = []

    ordered = sorted(
        detections,
        key=lambda d: d["confidence_score"],
        reverse=True
    )

    for detection in ordered:

        duplicate = any(
            calculate_iou(detection, existing) >= threshold
            and (
                not same_class_only or
                detection["detected_class"] ==
                existing["detected_class"]
            )
            for existing in kept
        )

        if not duplicate:
            kept.append(detection)

    return kept


# Filter duplicates and conflicting detections
def filter_combined_detections(data):

    filtered = deepcopy(data)

    safety_objects = remove_duplicates(
        data["safety_objects"],
        same_class_only=True
    )

    obstacles = remove_duplicates(
        data["obstacles"]
    )

    accepted = []
    conflicts = []

    for obstacle in obstacles:

        matches = [
            safety for safety in safety_objects
            if calculate_iou(obstacle, safety) >= 0.60
        ]

        if matches:

            conflicts.append({
                **obstacle,
                "review_reason": "Safety object overlap",
                "matched_safety_classes": [
                    s["detected_class"]
                    for s in matches
                ]
            })

        else:
            accepted.append(obstacle)

    filtered["safety_objects"] = safety_objects
    filtered["obstacles"] = accepted
    filtered["conflicting_detections"] = conflicts

    return filtered


# Run both detection models
def detect_combined(image_path):

    image_path = Path(image_path)

    if not image_path.is_file():
        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    start_time = time.perf_counter()

    safety_result = analyze_image(image_path)
    obstacle_result = detect_obstacles(image_path)

    if (
        safety_result["image_width"],
        safety_result["image_height"]
    ) != (
        obstacle_result["image_width"],
        obstacle_result["image_height"]
    ):
        raise ValueError(
            "Image dimensions do not match"
        )

    safety_objects = convert_detections(
        safety_result["detections"]
    )

    obstacles = convert_detections(
        obstacle_result["detections"]
    )

    data = {
        "analysis_status": "completed",
        "image_name": image_path.name,
        "image_width": safety_result["image_width"],
        "image_height": safety_result["image_height"],
        "safety_objects": safety_objects,
        "obstacles": obstacles,
        "safety_model_metadata": safety_result["model_metadata"],
        "obstacle_model_metadata": obstacle_result["model_metadata"]
    }

    filtered = filter_combined_detections(data)

    filtered["detection_summary"] = {
        "raw_safety_objects": len(safety_objects),
        "raw_obstacles": len(obstacles),

        "final_safety_objects": len(
            filtered["safety_objects"]
        ),

        "final_obstacles": len(
            filtered["obstacles"]
        ),

        "conflicting_detections": len(
            filtered["conflicting_detections"]
        )
    }

    filtered["processing_time"] = round(
        time.perf_counter() - start_time, 3
    )

    return filtered
