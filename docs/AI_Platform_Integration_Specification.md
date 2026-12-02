# RASD — AI–Platform Integration Specification

| Field | Value |
|---|---|
| Project | RASD — Smart Safety Inspection Platform |
| Workstream | WS3 — System Integration |
| Contract | 1.0 (additive to analysis version 2.0) |
| Scope | Senior Project 1, image-based single-image MVP |
| Status | Implemented draft; team review and local acceptance pending |

## 1. Responsibility and scope

The platform submits an image and building/zone identifiers to the backend. The backend calls the CV pipeline, persists the resulting inspection, serves visual evidence and structured findings, and generates a report only on explicit request. AI members own model training, weights, class thresholds, and spatial-analysis logic. WS3 owns the stable interface, data integrity, persistence, report integration, and end-to-end verification. This specification records the implemented interface; it does not represent formal team approval. It does not cover video, scheduling, follow-up, reinspection, or regulatory certification.

## 2. Submission and API contract

| Method and route | Request | Result |
|---|---|---|
| `GET /api/buildings` | None | Registered buildings and zone counts |
| `GET /api/buildings/{building_id}/zones` | Building ID | Zones belonging to that building |
| `POST /api/upload` | Multipart `building_id` (int), `zone_id` (int), `image` (JPEG or PNG; max 20 MB) | HTTP 201; saved inspection and image IDs, `analysis_results`, `annotated_image_url` |
| `GET /api/inspections` | None | Saved inspection history and availability flags |
| `GET /api/inspections/{id}/analysis` | Inspection ID | Saved inspection metadata, structured analysis, image URL, availability flags |
| `GET /api/inspections/{id}/image` | Inspection ID | Original evidence as orientation-consistent PNG |
| `POST /api/inspections/{id}/report` | Inspection ID | Generated or cached narrative and saved PDF reference |
| `GET /api/inspections/{id}/report` | Inspection ID | Saved report metadata, raw analysis and cached generated report, when available |
| `GET /api/inspections/{id}/report/pdf` | Inspection ID | Rebuild PDF from saved evidence and cached narrative, then return a non-cacheable attachment. No CV or Gemini call. |
| `POST /api/inspections/{id}/report/pdf/refresh` | Inspection ID | Rebuild PDF from saved CV evidence and cached narrative; return `pdf_url` (legacy compatibility endpoint, no separate UI button). Does not run CV or Gemini. Returns 409 if cached report is absent. |

Example upload (PowerShell with curl.exe; use a registered building and its actual zone):

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/upload -F "building_id=1" -F "zone_id=1" -F "image=@C:/path/to/test.jpg"
```

The server validates the actual image format, file size and building–zone relationship. Generated UUID filenames are used for uploaded files, not the original user filename. The backend returns structured HTTP errors for invalid input, unavailable results, incompatibility, and report generation failures. An incompatible new CV result fails before database persistence; the existing upload and intermediate-output cleanup policy remains unchanged.

## 3. Computer vision contract

Producer: `ai.inspection_pipeline.run_inspection(image_path)`. Consumer: FastAPI and its database, interactive viewer, history, and report paths.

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

The coordinates are pixel-space XYWH relative to the original oriented image, with the origin at the top left; they are not normalized. Confidence is a finite number between 0 and 1, not a hazard probability; percentage conversion is presentation only. A region is either an XYWH object or null. Safety model classes currently configured: `emergency_exit`, `exit_sign`, `fire_extinguisher`, `fire_hose`. The obstacle model uses an independently configured vocabulary. The validator checks supported statuses, coordinates and confidence, assessed-object identities, counts, image/output references, review flag, and provenance. Extra fields can be added without changing the required shape. An image-level alert has `alert_type`, `status`, `reason`; it is not an object-level detection.

`inspection_summary` fields: `total_safety_objects`, `total_obstacles`, `potentially_blocked`, `requires_review`, `no_obstruction_detected`, `total_review_alerts`. A zero count does not prove the absence of a hazard. The currently implemented overall-status rule prioritizes potentially blocked objects, followed by review alerts or objects requiring review, then no obstruction detected. Changing this rule requires a coordinated contract/validator update.

## 4. Model lineage and upgrade procedure

New JSON results include `model_provenance.release_id` (SHA-256 of the canonical lineage object), `safety_model` and `obstacle_model` (weight filename, full SHA-256 of the loaded file, class list, effective inference settings), `pipeline_code_sha256`, and `ultralytics_version`. A changed weight file, threshold/configuration, or tracked module changes the computed release ID upon restart. Each cached model retains the hash computed when it loaded, not the hash of a subsequently replaced file. The web report and PDF show the shortened release ID; full values are retained in the saved analysis JSON/API. The release fingerprint is not a performance score, cryptographic signature, or formal training-registry version. It does not capture the complete training dataset, random state, OS, dependency lockfile, or hardware environment.

1. Back up the previous trusted weights/config and preserve their evaluation evidence.
2. Stop the server; update the approved weights and any approved configuration/code. Existing paths are `ai/weights/best.pt`, project-root `yolov8m-worldv2.pt`, and `ai/config/confidence_thresholds.json`. Keep class names aligned with threshold keys. Do not edit files while the server is running.
3. Restart the server, run regression tests, and run controlled sample inspections (clear, blocked, missing exit, empty image, difficult images).
4. Compare the new inspection's release ID and results to the baseline; validate accuracy separately against labeled test data. Obtain AI/WS3 approval before adopting a release.
5. Roll back by stopping the server, restoring the previous approved weights/config/code, and restarting. Existing inspection files remain unchanged.

Legacy inspections remain readable. Records without provenance are marked “not recorded (legacy)” rather than assigning a current release retroactively. This release records metadata in the persisted inspection JSON, not a new MySQL column. Back up both database and inspection/report directories together. For incompatible output changes (field removals/renames, coordinate units, status taxonomy, multi-image support), introduce a versioned contract and update consumers before release.

## 5. Storage and report integration

The existing transaction stores Inspection, Images and AI_Analysis in MySQL. Image and analysis JSON/annotated image live on disk; the image filename links the records. The report is explicitly generated and its narrative and PDF are saved in `backend/reports`. Gemini receives structured analysis and inspection context, excluding internal lineage hashes; original CV results remain the source of truth for counts, coordinates and statuses. PDF download rebuilds the canonical PDF using cached narrative and saved evidence only, and does not re-run the AI model or call Gemini. Old stored PDFs are updated on the next download; copies already downloaded remain unchanged. The A4 PDF summarizes up to four findings by verification priority and refers readers to the electronic report for complete details. The original photo with vector overlays is preferred; the saved annotated photo is used as a clearly marked fallback if the original is missing or dimensions differ. Candidate obstacles/conflicts are not confirmed hazards.

## 6. Acceptance and ownership

| Test | Acceptance criterion |
|---|---|
| Valid upload | Correct location, saved IDs, valid contract, model lineage, visual evidence |
| Invalid schema | No database write for incompatible new CV result |
| Empty detection | Review flag and alert; never claim the area is safe |
| Version upgrade | New result records new lineage; saved old result remains unchanged |
| Saved report | Open with GET; no inference or Gemini generation |
| PDF download | Uses cached report only; single-page PDF; correct original geometry or marked fallback |
| UI history | Stored inspection and report remain accessible, including legacy supported records |
| Safety validation | Compare against labeled blocked/clear samples; document false negatives and false positives |

Approval: AI producer and platform/WS3 consumer should review field meanings, status rules, and the upgrade procedure. Record team acceptance, test evidence, defects, and release date in the WS3 validation report. The observed emergency-exit false negative is a model limitation, not corrected by this interface update. Local MySQL/model and usability acceptance remain pending.
