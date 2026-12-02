
"""Unit tests for RASD reporting workflow."""

from datetime import datetime
from pathlib import Path

import pytest

from fastapi.testclient import TestClient
from backend.main import app


client = TestClient(app)

REPORT_URL = "/api/inspections/100/report"
IMAGE_FILENAME = "a" * 32 + ".jpg"


@pytest.fixture
def setup_reporting(mocker, tmp_path):

    upload_dir = tmp_path / "uploads"
    output_dir = tmp_path / "outputs"
    upload_dir.mkdir()
    output_dir.mkdir()
    mocker.patch("backend.main.UPLOAD_DIR", upload_dir)
    mocker.patch("backend.main.INSPECTION_OUTPUT_DIR", output_dir)

    report_data = {
        "report_status": "ready",

        "report": {
            "report_id": 200,
            "report_file": None
        },

        "inspection": {
            "inspection_id": 100,
            "building_name": "Test Hospital",
            "building_type": "Hospital",
            "building_address": "Jeddah",
            "floor_number": 1,
            "zone_name": "Emergency Exit Area",
            "inspection_date": datetime(2026, 11, 27),
            "inspector_name": "Test Inspector",
            "image_path": f"uploads/{IMAGE_FILENAME}"
        },

        "analysis_results": {
            "analysis_status": "completed",
            "overall_status": "Requires Review",
            "annotated_filename": f"{Path(IMAGE_FILENAME).stem}_inspection.jpg",
            "image_name": IMAGE_FILENAME,
            "image_width": 100,
            "image_height": 100,
            "safety_analysis": [],
            "review_alerts": [],
            "requires_manual_review": True
        }
    }

    generated_report = {
        "inspection": {
            "inspection_id": "100"
        },
        "content": {
            "report_title": "RASD Test Report",
            "executive_summary": "Manual review required.",
            "overall_status": "Review Required",
            "findings": [],
            "inspector_review_required": True
        },
        "model": "test-model",
        "generated_at": "2026-11-27T05:00:00+00:00"
    }

    connection = mocker.MagicMock()

    return {

        "load_inspection": mocker.patch(
            "backend.main.load_inspection_report",
            return_value=report_data
        ),

        "load_json": mocker.patch(
            "backend.main.load_report_json",
            return_value=None
        ),

        "save_json": mocker.patch(
            "backend.main.save_report_json"
        ),

        "gemini": mocker.patch(
            "backend.main.generate_gemini_report",
            return_value=generated_report
        ),

        "pdf": mocker.patch(
            "backend.main.generate_report_pdf",
            return_value=(
                tmp_path / "inspection_100_report.pdf"
            )
        ),

        "database": mocker.patch(
            "backend.main.get_connection",
            return_value=connection
        ),

        "connection": connection,
        "generated_report": generated_report,
        "report_data": report_data,
        "upload_dir": upload_dir,
        "output_dir": output_dir
    }


def test_generate_new_report(setup_reporting):

    mocks = setup_reporting

    response = client.post(REPORT_URL)

    assert response.status_code == 200

    result = response.json()

    assert result["report"]["report_id"] == 200

    assert result["pdf_filename"] == (
        "inspection_100_report.pdf"
    )

    assert result["report"]["report_file"] == (
        "reports/inspection_100_report.pdf"
    )

    mocks["load_inspection"].assert_called_once_with(
        100,
        generate=True
    )

    mocks["gemini"].assert_called_once()

    gemini_input = mocks["gemini"].call_args.args[0]

    assert gemini_input["inspection"]["inspection_id"] == "100"

    assert gemini_input["inspection"]["building_name"] == (
        "Test Hospital"
    )

    assert gemini_input["overall_status"] == "Requires Review"

    mocks["save_json"].assert_called_once_with(
        100,
        mocks["generated_report"]
    )

    mocks["pdf"].assert_called_once_with(
        100,
        mocks["generated_report"],
        mocks["output_dir"] / f"{Path(IMAGE_FILENAME).stem}_inspection.jpg",
        original_image_path=mocks["upload_dir"] / IMAGE_FILENAME,
        analysis_results=mocks["report_data"]["analysis_results"]
    )

    cursor = mocks["connection"].cursor.return_value

    assert cursor.execute.call_args.args[1] == (
        "reports/inspection_100_report.pdf",
        100
    )

    mocks["connection"].commit.assert_called_once()


def test_reuse_saved_report(setup_reporting):

    mocks = setup_reporting

    mocks["load_json"].return_value = (
        mocks["generated_report"]
    )

    response = client.post(REPORT_URL)

    assert response.status_code == 200

    assert response.json()["generated_report"] == (
        mocks["generated_report"]
    )

    mocks["gemini"].assert_not_called()
    mocks["save_json"].assert_not_called()
    mocks["pdf"].assert_called_once_with(
        100,
        mocks["generated_report"],
        mocks["output_dir"] / f"{Path(IMAGE_FILENAME).stem}_inspection.jpg",
        original_image_path=mocks["upload_dir"] / IMAGE_FILENAME,
        analysis_results=mocks["report_data"]["analysis_results"]
    )


def test_get_saved_report(setup_reporting):

    mocks = setup_reporting

    mocks["load_json"].return_value = (
        mocks["generated_report"]
    )

    response = client.get(REPORT_URL)

    assert response.status_code == 200

    assert response.json()["generated_report"] == (
        mocks["generated_report"]
    )

    mocks["load_inspection"].assert_called_once_with(
        100,
        generate=False
    )

    mocks["gemini"].assert_not_called()
    mocks["save_json"].assert_not_called()
    mocks["pdf"].assert_not_called()


def test_gemini_generation_failure(setup_reporting):

    mocks = setup_reporting

    mocks["gemini"].side_effect = RuntimeError(
        "Simulated Gemini failure"
    )

    response = client.post(REPORT_URL)

    assert response.status_code == 502

    assert response.json()["detail"] == (
        "AI report generation failed"
    )

    mocks["save_json"].assert_not_called()
    mocks["pdf"].assert_not_called()
    mocks["database"].assert_not_called()


def test_pdf_generation_failure(setup_reporting):

    mocks = setup_reporting

    mocks["pdf"].side_effect = OSError(
        "Simulated PDF generation failure"
    )

    response = client.post(REPORT_URL)

    assert response.status_code == 500

    assert response.json()["detail"] == (
        "Failed to generate PDF report"
    )

    mocks["save_json"].assert_called_once()
    mocks["pdf"].assert_called_once()
    mocks["database"].assert_not_called()

def test_download_saved_pdf_without_reanalysis(setup_reporting, mocker):

    mocks = setup_reporting
    mocks["load_json"].return_value = mocks["generated_report"]
    cv = mocker.patch("backend.main.run_inspection")

    # The mock PDF renderer writes the derived file on demand.
    pdf_path = mocks["pdf"].return_value
    pdf_bytes = b"%PDF-1.4\nmock renderer output\n%%EOF\n"
    pdf_path.write_bytes(b"old cached PDF")

    def render(*args, **kwargs):
        pdf_path.write_bytes(pdf_bytes)
        return pdf_path

    mocks["pdf"].side_effect = render
    response = client.get(REPORT_URL + "/pdf")

    assert response.status_code == 200
    assert response.content == pdf_bytes
    assert response.headers["content-type"].startswith("application/pdf")
    assert "no-store" in response.headers["cache-control"]
    assert "inspection_100_report.pdf" in response.headers["content-disposition"]
    mocks["load_inspection"].assert_called_once_with(100, generate=False)
    mocks["load_json"].assert_called_once_with(100)
    mocks["pdf"].assert_called_once_with(
        100,
        mocks["generated_report"],
        mocks["output_dir"] / f"{Path(IMAGE_FILENAME).stem}_inspection.jpg",
        original_image_path=mocks["upload_dir"] / IMAGE_FILENAME,
        analysis_results=mocks["report_data"]["analysis_results"]
    )
    mocks["gemini"].assert_not_called()
    mocks["save_json"].assert_not_called()
    cv.assert_not_called()
    assert mocks["connection"].cursor.return_value.execute.call_args.args[1] == (
        "reports/inspection_100_report.pdf", 100
    )
    mocks["connection"].commit.assert_called_once()


def test_download_without_saved_report(setup_reporting, mocker):

    mocks = setup_reporting
    cv = mocker.patch("backend.main.run_inspection")
    response = client.get(REPORT_URL + "/pdf")

    assert response.status_code == 409
    assert response.json()["detail"] == "Generate the inspection report first"
    mocks["gemini"].assert_not_called()
    mocks["save_json"].assert_not_called()
    mocks["pdf"].assert_not_called()
    mocks["database"].assert_not_called()
    cv.assert_not_called()
