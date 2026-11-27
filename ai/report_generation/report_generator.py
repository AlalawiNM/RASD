"""Generate English RASD inspection-report content with Gemini.

This module generates structured report content only. It does not run Computer
Vision and does not render PDFs; PDF rendering belongs to the backend.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Union

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import ValidationError

from .report_schema import InspectionInput, ReportContent, GeneratedReport
from .prompt_template import SYSTEM_PROMPT, build_user_prompt

load_dotenv()
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


class ReportGenerationError(RuntimeError):
    """Raised when input, API configuration, or generated output is invalid."""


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
    """Generate a validated English report from existing CV/spatial results."""
    normalized = _normalize_input(inspection_data)
    key = api_key or os.getenv("GEMINI_API_KEY")
    if not key:
        raise ReportGenerationError(
            "GEMINI_API_KEY is missing. Add it to a local .env file; never commit it."
        )

    client = genai.Client(api_key=key)
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        response_mime_type="application/json",
        response_schema=ReportContent,
        temperature=0.2,
    )

    try:
        # Chat API avoids the SDK's advisory about direct Models.generate_content
        # calls and automatic function calling.
        chat = client.chats.create(model=model, config=config)
        response = chat.send_message(
            build_user_prompt(normalized.model_dump(mode="json", exclude_none=True))
        )
    except Exception as exc:
        raise ReportGenerationError(f"Gemini API request failed: {exc}") from exc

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


def save_report_json(report: dict, output_dir: str | Path = "reports") -> Path:
    """Save a generated report to a timestamped JSON file."""
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = target / f"rasd_inspection_report_{stamp}.json"
    output_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_path


def _sample_input() -> dict:
    """Synthetic smoke-test input only; not actual model output."""
    return {
        "inspection": {
            "building_name": "Building A",
            "zone": "Floor 2 - Corridor",
            "inspection_date": datetime.now().date().isoformat(),
        },
        "findings": [
            {
                "class_name": "fire_extinguisher",
                "status": "detected",
                "confidence": 0.94,
                "obstruction_status": "potentially_blocked",
                "count": 1,
            },
            {
                "class_name": "emergency_exit",
                "status": "not_detected_in_image",
            },
        ],
        "alerts": [
            {
                "code": "possible_missing_emergency_exit",
                "message": "Exit sign detected but no emergency exit detected in the same image.",
            }
        ],
        "analysis_summary": {
            "total_detections": 1,
            "potential_hazards": 1,
            "review_required": True,
        },
    }


if __name__ == "__main__":
    try:
        report = generate_inspection_report(_sample_input())
        output_path = save_report_json(report)
        print("RASD AI report generated successfully.")
        print(f"Model: {report['model']}")
        print(f"Overall status: {report['content']['overall_status']}")
        print(f"Findings generated: {len(report['content']['findings'])}")
        print(f"Saved JSON report: {output_path.resolve()}")
    except ReportGenerationError as exc:
        raise SystemExit(f"Report generation failed: {exc}") from exc
