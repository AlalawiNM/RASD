import json
from pathlib import Path
from ultralytics import YOLO
from threading import Lock
import time
from copy import deepcopy
from .model_provenance import file_sha256, model_record, class_names


# Project paths
BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "weights" / "best.pt"
OUTPUT_DIR = BASE_DIR / "outputs"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

THRESHOLDS_PATH = BASE_DIR / "config" / "confidence_thresholds.json"

with THRESHOLDS_PATH.open("r", encoding="utf-8") as file:
    CLASS_THRESHOLDS = json.load(file)

# Shared model instance
_model = None
_model_record = None
_model_lock = Lock()


# Load the safety-object model once and reuse it
# (checks that its classes match the confidence thresholds file)
def load_model():
    global _model, _model_record

    if _model is None:

        if not MODEL_PATH.is_file():
            raise FileNotFoundError(
                f"Model not found: {MODEL_PATH}"
            )

        digest = file_sha256(MODEL_PATH)
        candidate = YOLO(str(MODEL_PATH))
        if set(class_names(candidate)) != set(CLASS_THRESHOLDS):
            raise ValueError("Model classes do not match configured confidence thresholds")
        _model_record = model_record(MODEL_PATH, digest, candidate)
        _model = candidate

    return _model


# Analyze an uploaded inspection image
def analyze_image(image_path):

    image_path = Path(image_path)

    if not image_path.is_file():
        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    with _model_lock:

        model = load_model()

        start_time = time.perf_counter()

        results = model.predict(
            source=str(image_path),
            imgsz=640,
            conf=min(CLASS_THRESHOLDS.values()),
            iou=0.7,
            device="cpu",
            save=False,
            verbose=False
        )

        processing_time = round(
            time.perf_counter() - start_time, 3
        )

        metadata = {**deepcopy(_model_record), "imgsz": 640, "iou": 0.7,
                    "device": "cpu", "class_thresholds": dict(CLASS_THRESHOLDS),
                    "inference_conf": min(CLASS_THRESHOLDS.values())}
        result = results[0]

        detections = []

        # Extract detection results
        for index, box in enumerate(
            result.boxes, start=1
        ):

            class_id = int(box.cls.item())
            class_name = model.names[class_id]
            confidence = float(box.conf.item())
            threshold = CLASS_THRESHOLDS[class_name]
            if confidence < threshold:
                continue

            bbox = box.xyxy[0].tolist()

            detections.append({
                "detection_id": len(detections) + 1,
                "class_id": class_id,
                "class_name": class_name,
                "confidence": confidence,
                "confidence_percentage": round(
                    confidence * 100, 2
                ),
                "bounding_box": bbox
            })

        # Save annotated image
        output_filename = (
            f"{image_path.stem}_analyzed.jpg"
        )

        output_path = OUTPUT_DIR / output_filename

        result.save(filename=str(output_path))

    # Return structured analysis results
    return {
        "analysis_status": "success",
        "image_filename": image_path.name,
        "image_width": int(result.orig_shape[1]),
        "image_height": int(result.orig_shape[0]),
        "total_detections": len(detections),
        "processing_time": processing_time,
        "detections": detections,
        "model_metadata": metadata,
        "annotated_filename": output_filename
    }
