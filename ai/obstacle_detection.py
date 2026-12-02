
from pathlib import Path
from threading import Lock
from ultralytics import YOLOWorld
import time
from copy import deepcopy
from .model_provenance import file_sha256, model_record


# Model path
BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent

MODEL_PATH = PROJECT_DIR / "yolov8m-worldv2.pt"


# Obstacle classes defined by the RASD team
REFINED_CLASSES = [
    "chair",
    "table",
    "cardboard box",
    "storage box",
    "trash can",
    "bicycle",
    "shopping cart",
    "utility trolley",
    "ladder",
    "storage shelf",
    "wooden cabinet",
    "bench",
    "sofa",
    "backpack",
    "plastic bucket",
    "cleaning cart",
    "stacked boxes",
    "wooden pallet"
]


# Shared model instance
_model = None
_model_record = None
_model_lock = Lock()


# Load the obstacle model (YOLO-World) once and reuse it
def load_obstacle_model():

    global _model, _model_record

    if _model is None:

        if not MODEL_PATH.is_file():
            raise FileNotFoundError(
                f"Model not found: {MODEL_PATH}"
            )

        digest = file_sha256(MODEL_PATH)
        model = YOLOWorld(str(MODEL_PATH))
        model.set_classes(REFINED_CLASSES)

        _model_record = model_record(MODEL_PATH, digest, model)
        _model = model

    return _model


# Detect obstacle candidates in one image
def detect_obstacles(image_path, conf=0.25):

    image_path = Path(image_path)

    if not image_path.is_file():
        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    with _model_lock:

        model = load_obstacle_model()

        start_time = time.perf_counter()

        results = model.predict(
            source=str(image_path),
            imgsz=640,
            conf=conf,
            iou=0.5,
            device="cpu",
            save=False,
            verbose=False
        )

        processing_time = round(
            time.perf_counter() - start_time, 3
        )

        metadata = {**deepcopy(_model_record), "imgsz": 640, "iou": 0.5,
                    "device": "cpu", "confidence_threshold": conf}
        result = results[0]

        detections = []

        for index, box in enumerate(
            result.boxes, start=1
        ):

            class_id = int(box.cls.item())
            class_name = model.names[class_id]
            confidence = float(box.conf.item())

            detections.append({
                "detection_id": index,
                "class_id": class_id,
                "class_name": class_name,
                "confidence": confidence,
                "confidence_percentage": round(
                    confidence * 100, 2
                ),
                "bounding_box": box.xyxy[0].cpu().tolist(),
                "source": "obstacle_model"
            })

    return {
        "analysis_status": "success",
        "image_filename": image_path.name,
        "image_width": int(result.orig_shape[1]),
        "image_height": int(result.orig_shape[0]),
        "total_obstacles": len(detections),
        "processing_time": processing_time,
        "detections": detections,
        "model_metadata": metadata
    }
