# RASD – AI Report Generation

This folder contains **only the generative-AI report-writing component**. It does
not run YOLO11s, YOLO-World, image analysis, spatial analysis, or PDF rendering.

## What it does

1. Accepts inspection metadata and already-computed CV/spatial-analysis results.
2. Sends the normalized data to Gemini Flash.
3. Generates an English report with:
   - executive summary;
   - one narrative and recommendation per supplied finding;
   - alerts and limitations;
   - overall status and conclusion.
4. Validates the returned JSON against a Pydantic schema.

The backend can later render this structured report into the RASD PDF template.

## Provisional input contract

The integration contract is intentionally flexible until the CV/backend team
confirms its final output. The generator accepts this normalized shape:

```json
{
  "inspection": {
    "inspection_id": "INS-001",
    "building_name": "Building A",
    "building_type": "Educational",
    "building_location": "Jeddah",
    "floor": "2",
    "zone": "Corridor",
    "inspection_date": "2026-11-27"
  },
  "findings": [
    {
      "class_name": "fire_extinguisher",
      "status": "detected",
      "confidence": 0.94,
      "obstruction_status": "potentially_blocked",
      "count": 1,
      "location_in_image": "left side of the image"
    }
  ],
  "alerts": [],
  "analysis_summary": {
    "total_detections": 1,
    "potential_hazards": 1,
    "review_required": true
  },
  "image_references": [],
  "notes": null
}
```

Fields are optional where practical and unknown fields are tolerated. When the
team confirms its real JSON output, update only the adapter/normalization layer;
the prompt and report output schema can remain stable.

## Setup (Windows PowerShell)

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Add your Gemini API key to `.env`:

```env
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.5-flash
```

Never commit `.env` or expose the API key in frontend JavaScript.

## Run

From this folder:

```powershell
python -m report_generation.report_generator
```

Or call it from Python:

```python
from report_generation import generate_inspection_report

report = generate_inspection_report(inspection_json)
```

The function returns a Python dictionary containing `inspection`, `content`,
`source_data`, `model`, and `generated_at`.

## Output structure

- `content.executive_summary`
- `content.overall_status`
- `content.findings[]` (`title`, `observed_result`, `interpretation`,
  `recommendation`, `confidence_note`, `requires_manual_review`)
- `content.alerts_and_limitations[]`
- `content.conclusion`
- `content.inspector_review_required`

## Safety and accuracy rules

- Not detected in an uploaded image does not mean absent from the building.
- Obstruction labels are preliminary algorithmic results, not regulatory
  compliance determinations.
- The model must not invent detections, counts, locations, code references, or
  confidence values.
- All findings remain subject to inspector review.

## Tests

```powershell
pip install -r requirements-dev.txt
pytest -q
```

## Handoff to backend

The backend should:
1. call `generate_inspection_report()` after receiving completed CV/spatial JSON;
2. pass the returned report content to its PDF renderer;
3. store the original CV results and generated report together;
4. keep the Gemini API key server-side;
5. preserve image URLs/paths separately for the PDF renderer.

This component generates report text and structured data; it does not create
the PDF file itself.
