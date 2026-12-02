"""RASD inspection persistence: single-image and multi-image transactions."""

DEMO_INSPECTOR_EMAIL = "inspector@test.com"


# Insert one image + its AI analysis rows
def _store_image(cursor, inspection_id, zone_id, filename, analysis_results):
    cursor.execute("""
        INSERT INTO Images (inspection_id, zone_id, image_path)
        VALUES (%s, %s, %s)
    """, (inspection_id, zone_id, f"uploads/{filename}"))
    image_id = cursor.lastrowid

    summary = analysis_results["inspection_summary"]
    summary_lines = [
        f"Safety objects: {summary['total_safety_objects']}",
        f"Candidate obstacles: {summary['total_obstacles']}",
        f"Potentially blocked: {summary['potentially_blocked']}",
        f"Requires review: {summary['requires_review']}",
        f"Review alerts: {summary['total_review_alerts']}"
    ]
    for obj in analysis_results["safety_analysis"]:
        summary_lines.append(
            f"{obj['detected_class']}: {obj['status']} "
            f"(confidence: {obj['confidence_score'] * 100:.2f}%)"
        )
    for alert in analysis_results["review_alerts"]:
        summary_lines.append(f"Alert: {alert['alert_type']}")

    cursor.execute("""
        INSERT INTO AI_Analysis (image_id, detected_issue, safety_status, confidence_score)
        VALUES (%s, %s, %s, %s)
    """, (image_id, "\n".join(summary_lines), analysis_results["overall_status"], None))
    return {"image_id": image_id, "analysis_id": cursor.lastrowid,
            "stored_filename": filename}


# Save a multi-image inspection in one transaction
def save_inspection_batch(connection, building_id, zone_id, images):
    """Store one inspection with one or more successfully analyzed images.

    images: iterable of dicts with filename and analysis_results keys.
    All images belong to the same zone. Caller must finish image validation,
    inference and file storage before invoking this function. Failed writes
    roll back the entire database transaction; caller owns file cleanup.
    """
    images = list(images)
    if not images:
        raise ValueError("At least one analyzed image is required")
    names = [item["filename"] for item in images]
    if len(set(names)) != len(names):
        raise ValueError("Image filenames must be unique within an inspection")
    for item in images:
        filename = item["filename"]
        if not isinstance(filename, str) or not filename or any(c in filename for c in ("/", "\\")) or filename in (".", ".."):
            raise ValueError("Invalid stored image filename")
        analysis = item["analysis_results"]
        if analysis.get("analysis_status") not in (None, "completed"):
            raise ValueError("Only successfully analyzed images can be saved")
        if analysis.get("image_name", filename) != filename:
            raise ValueError("Analysis image reference does not match stored filename")

    cursor = connection.cursor(dictionary=True)
    try:
        connection.start_transaction()
        cursor.execute("""
            SELECT inspector_id FROM Inspector WHERE email = %s
        """, (DEMO_INSPECTOR_EMAIL,))
        inspectors = cursor.fetchall()
        if len(inspectors) != 1:
            raise ValueError("A unique demo inspector is required")
        inspector_id = inspectors[0]["inspector_id"]

        cursor.execute("""
            SELECT zone_id FROM Zone WHERE zone_id = %s AND building_id = %s
        """, (zone_id, building_id))
        if cursor.fetchone() is None:
            raise ValueError("Invalid building or zone")

        cursor.execute("""
            INSERT INTO Inspection (inspector_id, building_id, inspection_status)
            VALUES (%s, %s, %s)
        """, (inspector_id, building_id, "Completed"))
        inspection_id = cursor.lastrowid
        saved = [_store_image(cursor, inspection_id, zone_id, item["filename"],
                              item["analysis_results"]) for item in images]
        connection.commit()
        return {"database_status": "saved", "inspection_id": inspection_id,
                "inspector_id": inspector_id, "image_count": len(saved), "images": saved}
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()


# Save a single-image inspection
def save_inspection(connection, building_id, zone_id, filename, analysis_results):
    """Keep the existing single-image API and response contract unchanged."""
    result = save_inspection_batch(connection, building_id, zone_id, [
        {"filename": filename, "analysis_results": analysis_results}
    ])
    image = result["images"][0]
    return {"database_status": result["database_status"],
            "inspection_id": result["inspection_id"], "image_id": image["image_id"],
            "analysis_id": image["analysis_id"], "inspector_id": result["inspector_id"]}
