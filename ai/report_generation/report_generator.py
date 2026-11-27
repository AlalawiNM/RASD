"""Generate English RASD inspection-report content with the Gemini API.

This module generates report CONTENT only. PDF layout/rendering belongs to the
backend/integration layer. No Computer Vision inference is performed here.
"""
from __future__ import annotations

import os
import json
from datetime import datetime, timezone
from typing import Any, Dict, Union

from google import genai
from google.genai import types
from pydantic import ValidationError

from .report_schema import InspectionInput, ReportContent, GeneratedReport
from .prompt_template import SYSTEM_PROMPT, build_user_prompt


DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


class ReportGenerationError(RuntimeError):
    pass


def _normalize_input(data: Union[dict, InspectionInput]) -> InspectionInput:
    if isinstance(data, InspectionInput):
        return data
    try:
        return InspectionInput.model_validate(data)
    except ValidationError as exc:
        raise ReportGenerationError(f"Invalid inspection input: {exc}") from exc


def generate_inspection_report(
    inspection_data: Union[dict, InspectionInput],
    *,
    api_key: str | None = None,
    model: str = DEFAULT_MODEL,
) -> dict:
    """Return a validated report dictionary in English.

    `inspection_data` accepts the provisional normalized JSON contract. Extra
    input fields are preserved in `source_data` and tolerated for integration.
    """
    normalized = _normalize_input(inspection_data)
    key = api_key or os.getenv("GEMINI_API_KEY")
    if not key:
        raise ReportGenerationError(
            "GEMINI_API_KEY is missing. Add it to your environment; do not commit it."
        )

    client = genai.Client(api_key=key)
    schema = ReportContent.model_json_schema()
    response = client.models.generate_content(
        model=model,
        contents=build_user_prompt(normalized.model_dump(mode="json", exclude_none=True)),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.2,
        ),
    )

    raw_text = getattr(response, "text", None)
    if not raw_text:
        raise ReportGenerationError("Gemini returned an empty response.")

    try:
        content = ReportContent.model_validate_json(raw_text)
    except ValidationError as exc:
        raise ReportGenerationError(
            f"Gemini response did not match the report schema: {exc}"
        ) from exc

    return GeneratedReport(
        inspection=normalized.inspection,
        content=content,
        source_data=normalized.model_dump(mode="json", exclude_none=True),
        model=model,
        generated_at=datetime.now(timezone.utc).isoformat(),
    ).model_dump(mode="json")


if __name__ == "__main__":
    # Minimal local smoke example. Replace with real JSON from your team.
    sample = {
        "inspection": {
            "building_name": "Building A",
            "zone": "Floor 2 - Corridor",
            "inspection_date": "2026-11-27"
        },
        "findings": [
            {
                "class_name": "fire_extinguisher",
                "status": "detected",
                "confidence": 0.94,
                "obstruction_status": "potentially_blocked",
                "count": 1
            },
            {
                "class_name": "emergency_exit",
                "status": "not_detected_in_image"
            }
        ],
        "alerts": [
            {
                "code": "possible_missing_emergency_exit",
                "message": "Exit sign detected but no emergency exit detected in the same image."
            }
        ],
        "analysis_summary": {
            "total_detections": 1,
            "potential_hazards": 1,
            "review_required": True
        }
    }
    print(json.dumps(generate_inspection_report(sample), indent=2))
