
# RASD - Refined Spatial Analysis
# Analysis Version 2.0


# Estimated access region configuration
ACCESS_CONFIG = {
    "emergency_exit": {
        "side": 0.25,
        "top": 0.00,
        "bottom": 0.30,
        "start": 0.40
    },
    "fire_extinguisher": {
        "side": 0.50,
        "top": 0.00,
        "bottom": 0.50,
        "start": 0.30
    },
    "fire_hose": {
        "side": 0.35,
        "top": 0.00,
        "bottom": 0.50,
        "start": 0.30
    }
}


# Refined obstruction criteria
REFINED_SPATIAL_CONFIG = {
    "min_access_overlap": 0.05,
    "min_obstacle_overlap": 0.30,
    "high_access_overlap": 0.30
}


# Create an estimated access region
def create_access_region(obj, image_width, image_height):

    class_name = obj["detected_class"]

    if class_name not in ACCESS_CONFIG:
        return None

    config = ACCESS_CONFIG[class_name]

    x = obj["bbox_x"]
    y = obj["bbox_y"]
    w = obj["bbox_width"]
    h = obj["bbox_height"]

    x1 = max(0, x - w * config["side"])

    y1 = max(
        0,
        y + h * config["start"] - h * config["top"]
    )

    x2 = min(
        image_width,
        x + w + w * config["side"]
    )

    y2 = min(
        image_height,
        y + h + h * config["bottom"]
    )

    return {
        "bbox_x": x1,
        "bbox_y": y1,
        "bbox_width": x2 - x1,
        "bbox_height": y2 - y1
    }


# Calculate intersection area
def intersection_area(a, b):

    x1 = max(a["bbox_x"], b["bbox_x"])
    y1 = max(a["bbox_y"], b["bbox_y"])

    x2 = min(
        a["bbox_x"] + a["bbox_width"],
        b["bbox_x"] + b["bbox_width"]
    )

    y2 = min(
        a["bbox_y"] + a["bbox_height"],
        b["bbox_y"] + b["bbox_height"]
    )

    return max(0, x2 - x1) * max(0, y2 - y1)


# Analyze overlapping obstacles
def analyze_obstructions(
    obj,
    obstacles,
    image_width,
    image_height
):

    region = create_access_region(
        obj, image_width, image_height
    )

    if region is None:
        return []

    region_area = (
        region["bbox_width"] *
        region["bbox_height"]
    )

    findings = []

    for obstacle in obstacles:

        overlap = intersection_area(
            region, obstacle
        )

        obstacle_area = (
            obstacle["bbox_width"] *
            obstacle["bbox_height"]
        )

        if overlap <= 0:
            continue

        findings.append({
            "obstacle_class": obstacle["detected_class"],
            "confidence_score": obstacle["confidence_score"],
            "access_overlap": overlap / max(region_area, 1),
            "obstacle_overlap": overlap / max(obstacle_area, 1)
        })

    return findings


# Determine significant obstruction
def is_significant_obstruction(finding):

    access_overlap = finding["access_overlap"]
    obstacle_overlap = finding["obstacle_overlap"]

    standard_overlap = (
        access_overlap >=
        REFINED_SPATIAL_CONFIG["min_access_overlap"]
        and
        obstacle_overlap >=
        REFINED_SPATIAL_CONFIG["min_obstacle_overlap"]
    )

    high_overlap = (
        access_overlap >=
        REFINED_SPATIAL_CONFIG["high_access_overlap"]
    )

    return standard_overlap or high_overlap


# Classify each detected safety object
def classify_safety_status_refined(obj, data):

    image_width = data["image_width"]
    image_height = data["image_height"]

    region = create_access_region(
        obj, image_width, image_height
    )

    findings = analyze_obstructions(
        obj,
        data["obstacles"],
        image_width,
        image_height
    )

    conflicts = [
        conflict
        for conflict in data["conflicting_detections"]
        if intersection_area(obj, conflict) > 0
    ]

    significant = [
        finding
        for finding in findings
        if is_significant_obstruction(finding)
    ]

    if obj["detected_class"] == "exit_sign":

        status = "Requires Review"
        reason = "Exit sign visibility requires assessment."

    elif significant:

        status = "Potentially Blocked"
        reason = (
            "Significant overlap with the "
            "estimated access region."
        )

    elif conflicts:

        status = "Requires Review"
        reason = (
            "Conflicting detections between "
            "the two models."
        )

    elif findings:

        status = "Requires Review"
        reason = (
            "Possible obstruction with "
            "limited spatial overlap."
        )

    else:

        status = "No Obstruction Detected"
        reason = (
            "No obstruction identified within "
            "the estimated access region."
        )

    return {
        **obj,
        "status": status,
        "status_reason": reason,
        "access_region": region,
        "obstruction_findings": findings,
        "significant_obstacles": significant,
        "conflicting_detections": conflicts
    }


# Generate a missing-exit review alert
def check_missing_emergency_exit(data):

    safety_objects = data["safety_objects"]

    exit_signs = [
        obj for obj in safety_objects
        if obj["detected_class"] == "exit_sign"
    ]

    emergency_exits = [
        obj for obj in safety_objects
        if obj["detected_class"] == "emergency_exit"
    ]

    alerts = []

    if exit_signs and not emergency_exits:

        alerts.append({
            "alert_type": "Possible Missing Emergency Exit",
            "status": "Requires Review",
            "reason": (
                "Exit sign detected without "
                "an emergency exit detection."
            ),
            "detected_exit_signs": len(exit_signs),
            "detected_emergency_exits": len(emergency_exits),
            "detected_obstacles": len(data["obstacles"])
        })

    return alerts


# Produce the final image-level assessment
def analyze_image_safety_refined(data):

    safety_analysis = [
        classify_safety_status_refined(obj, data)
        for obj in data["safety_objects"]
    ]

    alerts = check_missing_emergency_exit(data)

    if not safety_analysis:

        alerts.append({
            "alert_type": "No Safety Objects Detected",
            "status": "Requires Review",
            "reason": (
                "No safety objects were detected "
                "in the image."
            )
        })

    statuses = [
        obj["status"]
        for obj in safety_analysis
    ]

    if "Potentially Blocked" in statuses:

        overall_status = "Potentially Blocked"

    elif alerts or "Requires Review" in statuses:

        overall_status = "Requires Review"

    else:

        overall_status = "No Obstruction Detected"

    return {
        **data,
        "inspection_status": "Analysis Completed",
        "overall_status": overall_status,
        "safety_analysis": safety_analysis,
        "review_alerts": alerts,
        "requires_manual_review": (
            overall_status != "No Obstruction Detected"
        ),
        "analysis_version": "2.0"
    }
