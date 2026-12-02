"""Model lineage and validation for new RASD inspection results."""
from hashlib import sha256
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError
import json
import math

CONTRACT_VERSION = "1.0"
STATUSES = {"Potentially Blocked", "Requires Review", "No Obstruction Detected"}


# Fingerprint of a file (used to know exactly which weights produced a result)
def file_sha256(path):
    digest = sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


# Class names the YOLO model was trained on
def class_names(model):
    names = model.names
    return [names[k] for k in sorted(names)] if isinstance(names, dict) else list(names)


# Small record of one model: file, hash and classes
def model_record(path, digest, model):
    return {"weights_filename": Path(path).name, "weights_sha256": digest,
            "classes": class_names(model)}


# Hashes of the analysis code files
def pipeline_fingerprints():
    base = Path(__file__).resolve().parent
    return {name: file_sha256(base / name) for name in (
        "inference.py", "obstacle_detection.py", "combined_detection.py",
        "spatial_analysis.py", "visualization.py", "inspection_pipeline.py", "model_provenance.py")}


# Combine both models + code into one "release" record saved with each result
def build_provenance(safety, obstacle, code):
    try:
        library = version("ultralytics")
    except PackageNotFoundError:
        library = "unknown"
    data = {"safety_model": safety, "obstacle_model": obstacle,
            "pipeline_code_sha256": code, "ultralytics_version": library}
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {**data, "release_id": sha256(canonical.encode("utf-8")).hexdigest()}


# Check that a result JSON has every field the backend expects
def validate_inspection(data, image_name):
    """Fail closed on an incompatible new result; do not modify or reclassify it."""
    def require(condition, message):
        if not condition:
            raise ValueError("Inspection contract: " + message)
    def number(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    def box(item, label):
        require(isinstance(item, dict), label + " must be an object")
        v = [item.get(k) for k in ("bbox_x", "bbox_y", "bbox_width", "bbox_height")]
        require(all(number(x) for x in v) and v[2] > 0 and v[3] > 0, label + " invalid box")
        require(v[0] >= -0.01 and v[1] >= -0.01 and v[0]+v[2] <= w+0.01 and v[1]+v[3] <= h+0.01, label + " box outside image")
    require(data.get("analysis_status") == "completed", "analysis not completed")
    require(data.get("image_name") == image_name, "image reference mismatch")
    w,h = data.get("image_width"),data.get("image_height")
    require(type(w) is int and type(h) is int and w > 0 and h > 0, "invalid image dimensions")
    for key in ("safety_objects", "obstacles", "conflicting_detections", "safety_analysis", "review_alerts"):
        require(isinstance(data.get(key), list), key + " must be an array")
    for key in ("safety_objects", "obstacles", "conflicting_detections", "safety_analysis"):
        for item in data[key]:
            box(item, key)
            require(isinstance(item.get("detected_class"), str) and bool(item["detected_class"].strip()), "missing detection class")
            v = item.get("confidence_score")
            require(number(v) and 0 <= v <= 1, "confidence must be in [0,1]")
            if key == "safety_analysis":
                require(item.get("status") in STATUSES, "unsupported object status")
                require(isinstance(item.get("status_reason"), str), "missing status reason")
                require("access_region" in item, "missing access region")
                if item["access_region"] is not None: box(item["access_region"], "access region")
                for field in ("obstruction_findings", "significant_obstacles", "conflicting_detections"):
                    require(isinstance(item.get(field), list), field + " must be an array")
    for alert in data["review_alerts"]:
        require(isinstance(alert,dict) and all(isinstance(alert.get(k),str) for k in ("alert_type","status","reason")), "invalid review alert")
    objects = data["safety_analysis"]
    require(len(objects) == len(data["safety_objects"]), "assessment count mismatch")
    def identity(item):
        return tuple(item[k] for k in ("detected_class","confidence_score","bbox_x","bbox_y","bbox_width","bbox_height"))
    require(sorted(map(identity, objects)) == sorted(map(identity, data["safety_objects"])), "assessment identities mismatch")
    expected = {"total_safety_objects": len(objects), "total_obstacles": len(data["obstacles"]),
        "potentially_blocked": sum(o["status"] == "Potentially Blocked" for o in objects),
        "requires_review": sum(o["status"] == "Requires Review" for o in objects),
        "no_obstruction_detected": sum(o["status"] == "No Obstruction Detected" for o in objects),
        "total_review_alerts": len(data["review_alerts"])}
    summary = data.get("inspection_summary")
    require(isinstance(summary,dict) and all(type(summary.get(k)) is int and summary[k] == v for k,v in expected.items()), "summary count mismatch")
    status = ("Potentially Blocked" if expected["potentially_blocked"] else
              "Requires Review" if expected["requires_review"] or data["review_alerts"] or not objects else "No Obstruction Detected")
    require(data.get("overall_status") == status, "overall status mismatch")
    require(type(data.get("requires_manual_review")) is bool and data["requires_manual_review"] == (status != "No Obstruction Detected"), "review flag mismatch")
    require(isinstance(data.get("analysis_version"), str), "missing analysis version")
    require(data.get("contract_version") == CONTRACT_VERSION, "unknown contract version")
    provenance = data.get("model_provenance")
    require(isinstance(provenance,dict), "missing model provenance")
    for key in ("release_id",):
        value = provenance.get(key)
        require(isinstance(value,str) and len(value)==64 and all(c in "0123456789abcdef" for c in value), "invalid release id")
    for key in ("safety_model", "obstacle_model"):
        record = provenance.get(key)
        require(isinstance(record,dict), "missing " + key)
        value = record.get("weights_sha256")
        require(isinstance(value,str) and len(value)==64 and all(c in "0123456789abcdef" for c in value), "invalid weights hash")
    require(data.get("annotated_filename") == Path(image_name).stem+"_inspection.jpg", "annotated image reference mismatch")
    require(data.get("result_filename") == Path(image_name).stem+"_inspection.json", "result reference mismatch")
