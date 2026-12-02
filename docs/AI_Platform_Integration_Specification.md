# RASD — AI–Platform Integration Specification

| Field | Value |
|---|---|
| Project | RASD — Smart Safety Inspection Platform |
| Workstream | WS3 — System Integration |
| Contract | 1.0 (additive to analysis version 2.0) |
| Scope | Senior Project 1, image-based MVP (single and multiple images) |
| Status | Implemented and locally tested; formal team acceptance not recorded |

## 1. Responsibility and scope

In WS3, we connected the AI pipeline to the web platform and MySQL database. The inspector selects a building and zone, uploads images, reviews the analysis and requests a report. The backend connects these steps so the inspector can return to saved inspections later.

The AI team is responsible for model training, weights, confidence thresholds and spatial analysis. WS3 is responsible for passing data between components, saving results, integrating reports and testing the complete workflow. This document describes our implementation, not formal approval or regulatory certification. Video, scheduling, follow-up and reinspection are outside the current scope.

## 2. Submission and API contract

| Method and route | Request | Result |
|---|---|---|
| `GET /api/buildings` | None | Buildings and zone counts |
| `GET /api/buildings/{building_id}/zones` | Building ID | Zones in the selected building |
| `POST /api/buildings` | Building details | New building |
| `POST /api/buildings/{building_id}/zones` | Zone details | New zone in the building |
| `POST /api/upload` | Multipart `building_id`, `zone_id`, `image` | HTTP 201; saved inspection and analysis |
| `POST /api/upload/batch` | Multipart `building_id`, `zone_id`, repeated `images` | HTTP 201; one inspection with its saved images and analyses |
| `GET /api/inspections` | None | Inspection history and availability flags |
| `GET /api/inspections/{id}/history-detail` | Inspection ID | Inspection details, saved image results and summary |
| `GET /api/inspections/{id}/analysis` | Inspection ID | Saved single-image analysis |
| `GET /api/inspections/{id}/image` | Inspection ID | Original single-image evidence as PNG |
| `GET /api/inspections/{id}/images` | Inspection ID | Saved images and analysis results |
| `GET /api/inspections/{id}/images/{image_id}/image` | Inspection and image IDs | Original evidence for the selected image |
| `POST /api/inspections/{id}/report` | Inspection ID | Generate or reuse single-image report and save PDF |
| `GET /api/inspections/{id}/report` | Inspection ID | Retrieve saved single-image report |
| `GET /api/inspections/{id}/report/pdf` | Inspection ID | Download PDF from saved evidence and report |
| `POST /api/inspections/{id}/report/batch` | Inspection ID | Generate or reuse combined report narrative |
| `GET /api/inspections/{id}/report/batch` | Inspection ID | Retrieve saved combined report |
| `POST /api/inspections/{id}/report/batch/publish` | Inspection ID | Generate or reuse combined narrative, save PDF and report record |
| `GET /api/inspections/{id}/report/batch/pdf` | Inspection ID | Download combined PDF using saved evidence and narrative |

The upload routes support JPEG (including JFIF), PNG and HEIC/HEIF when HEIF support is installed. Each image is limited to 20 MiB and 40 million pixels. A batch can contain 1-10 images, with limits of 80 MiB and 80 million pixels in total. All images belong to the same selected building and zone. Combined reports require 2-10 saved images.

Example upload (PowerShell with curl.exe; use a registered building and its actual zone):

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/upload -F "building_id=1" -F "zone_id=1" -F "image=@C:/path/to/test.jpg"
```

The backend checks the image format, size and building-zone relationship before analysis. It gives each saved image a UUID filename. If a batch contains an invalid image or AI analysis fails, it does not save a partial inspection. Results are stored together in a database transaction; the API returns an error if the request cannot be completed.

## 3. Computer vision contract

The function `ai.inspection_pipeline.run_inspection(image_path)` returns a structured result for each image. The backend uses these fields to save results and display findings in the interface, history and reports.

| Field | Type | Meaning |
|---|---|---|
| `analysis_status` | string | `completed` on successful CV output |
| `image_name` | string | Saved input filename |
| `image_width`, `image_height` | positive integers | Dimensions of the oriented input used for inference |
| `safety_objects` | array | Accepted safety-object detections |
| `obstacles` | array | Accepted candidate obstacle detections; not confirmed hazards |
| `conflicting_detections` | array | Detections with overlapping safety objects requiring review |
| `safety_analysis` | array | One assessed record per accepted safety object |
| `review_alerts` | array | Image-level review alerts, including missed/undetected objects |
| `overall_status` | enum | `Potentially Blocked`, `Requires Review`, `No Obstruction Detected` |
| `requires_manual_review` | boolean | Whether the algorithm flags manual review |
| `inspection_summary` | object | Counts derived from the arrays |
| `analysis_version` | string | Spatial assessment algorithm version (currently `2.0`) |
| `annotated_filename`, `result_filename` | strings | Canonical image/JSON output names |
| `contract_version` | string | `1.0` for newly validated results |
| `model_provenance` | object | Recorded lineage of the actual loaded models and settings |

Detection example (illustrative only):

```json
{
  "detected_class": "emergency_exit",
  "confidence_score": 0.92,
  "bbox_x": 120.0,
  "bbox_y": 50.0,
  "bbox_width": 200.0,
  "bbox_height": 400.0,
  "status": "Potentially Blocked",
  "status_reason": "Estimated access-region overlap.",
  "access_region": {"bbox_x": 80.0, "bbox_y": 200.0, "bbox_width": 300.0, "bbox_height": 250.0},
  "obstruction_findings": [],
  "significant_obstacles": [],
  "conflicting_detections": []
}
```

Bounding boxes use XYWH pixel coordinates in the oriented image, starting from the top-left corner. The coordinates are not normalized. Confidence ranges from 0 to 1 and describes object detection confidence, not the probability of a hazard. The interface may display it as a percentage. A region is either an XYWH object or null. Safety model classes currently configured: `emergency_exit`, `exit_sign`, `fire_extinguisher`, `fire_hose`. The obstacle model uses an independently configured vocabulary. The validator checks supported statuses, coordinates and confidence, assessed-object identities, counts, image/output references, review flag, and provenance. Extra fields can be added without changing the required shape. An image-level alert has `alert_type`, `status`, `reason`; it is not an object-level detection.

`inspection_summary` fields: `total_safety_objects`, `total_obstacles`, `potentially_blocked`, `requires_review`, `no_obstruction_detected`, `total_review_alerts`. A zero count does not prove the absence of a hazard. The overall status gives priority to potentially blocked objects, then to review alerts or objects requiring review, then to no obstruction detected. For multiple images, the summary counts image-level observations, not unique physical objects across images. Changing this rule requires a coordinated contract/validator update.

## 4. Model version tracking

We record model information in `model_provenance` so that saved results can be linked to the models and settings used during analysis. The record contains the weight filenames and SHA-256 hashes, class lists, inference settings, `pipeline_code_sha256`, `ultralytics_version` and `release_id`. The release ID changes when a tracked model, setting or code file changes and the pipeline is reloaded. The web report and PDF display a shortened release ID, while the full record is stored with the analysis JSON. Older results without this information are marked as legacy. This identifier is not an accuracy score or a complete record of the training environment.

When updating the models:

1. Back up the previous approved weights and configuration.
2. Stop the server and update the approved model files or settings. Keep the paths and class names consistent with `ai/weights/best.pt`, `yolov8m-worldv2.pt` and `ai/config/confidence_thresholds.json`.
3. Restart the server, run the automated tests and test sample images with clear, blocked and uncertain cases.
4. Compare the new release ID and results with the previous version. Evaluate accuracy separately using labeled data and agree on the update with the AI and integration teams.
5. If needed, restore the previous approved files and restart the server. Do not rewrite saved inspections.

Back up the database and saved inspection files together. If future changes break the result format, update the contract version and the components that read it.

## 5. Storage and report integration

MySQL stores the inspection, image references and analysis records in `Inspection`, `Images` and `AI_Analysis`. The original images are saved in `backend/uploads/`, and the annotated images and analysis JSON are saved in `ai/outputs/inspections/`. The image filename links the stored files to the database records. Multiple images can belong to the same inspection.

When the inspector requests a report, Gemini writes the narrative using the saved computer vision evidence. For a single image, it receives the inspection context and analysis without the internal model-lineage fields. For a combined report, Gemini receives findings and alerts with image-specific IDs. The system checks those IDs and keeps the original detection counts, coordinates and statuses from the CV results. It does not ask Gemini to confirm an actual safety violation.

The narrative JSON and PDF are saved in `backend/reports/`, and the published report reference is stored in `Inspection_Reports`. Downloading a PDF uses saved evidence and the saved narrative; it does not call Gemini or run detection again. The single-image PDF is a one-page summary with up to four prioritized findings, while the combined PDF contains an overview and image-level details. The original photo is preferred for overlays, with a marked annotated-image fallback when needed.

## 6. Acceptance and ownership

| Test | Acceptance criterion |
|---|---|
| Valid upload | Correct location, saved IDs, valid contract, model lineage, visual evidence |
| Invalid schema | No database write for incompatible new CV result |
| Empty detection | Review flag and alert; never claim the area is safe |
| Version upgrade | New result records new lineage; saved old result remains unchanged |
| Saved report | Open with GET; no inference or Gemini generation |
| PDF download | Uses saved report and evidence; single-page or combined PDF; correct original geometry or marked fallback |
| UI history | Stored inspection and report remain accessible, including legacy supported records |
| Safety validation | Compare against labeled blocked/clear samples; document false negatives and false positives |

## 7. Testing and limitations

The integrated test suite returned 99 passed and one pytest deprecation warning during local testing before this documentation update. The tests cover the single-image and batch workflows, saved evidence, database integration, reports, PDF export and browser interactions. These automated tests do not establish real-world detection accuracy or formal team acceptance.

We also exercised the workflow locally with sample images, including single and combined reports. Model errors remain possible. For example, a missed emergency-exit detection does not mean the exit is absent. Image overlap does not prove a physical obstruction, and detection confidence is not a safety score. Inspectors must verify potential hazards on site. Further evaluation on labeled images and formal team acceptance should be recorded separately.
