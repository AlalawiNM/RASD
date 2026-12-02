
"""Unit tests for RASD AI analysis integration."""

from io import BytesIO

import pytest

from PIL import Image
from fastapi.testclient import TestClient
from backend.main import app


client = TestClient(app)


@pytest.fixture
def setup_analysis(mocker, tmp_path):

    connection = mocker.MagicMock()

    connection.cursor.return_value.fetchone.return_value = (4,)

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    mocker.patch(
        "backend.main.UPLOAD_DIR",
        tmp_path
    )

    analysis_mock = mocker.patch(
        "backend.main.run_inspection"
    )

    database_mock = mocker.patch(
        "backend.main.save_inspection",
        return_value={
            "database_status": "success",
            "inspection_id": 100,
            "image_id": 200,
            "analysis_id": 300,
            "inspector_id": 1
        }
    )

    image = Image.new(
        "RGB",
        (100, 100),
        color="white"
    )

    buffer = BytesIO()
    image.save(buffer, format="JPEG")

    return analysis_mock, database_mock, buffer.getvalue()


def upload_image(image_bytes):

    return client.post(
        "/api/upload",
        data={
            "building_id": 2,
            "zone_id": 4
        },
        files={
            "image": (
                "test.jpg",
                image_bytes,
                "image/jpeg"
            )
        }
    )


def test_ai_returns_detection_results(setup_analysis):

    analysis_mock, database_mock, image_bytes = setup_analysis

    expected_results = {
        "analysis_status": "completed",
        "image_width": 100,
        "image_height": 100,
        "overall_status": "Potentially Blocked",
        "annotated_filename": "test_inspection.jpg",
        "requires_manual_review": True,
        "safety_analysis": [
            {
                "detected_class": "fire_extinguisher",
                "confidence_score": 0.95,
                "bbox_x": 10,
                "bbox_y": 20,
                "bbox_width": 30,
                "bbox_height": 40,
                "status": "Potentially Blocked",
                "status_reason": "Estimated access overlap"
            }
        ],
        "inspection_summary": {
            "total_safety_objects": 1,
            "total_obstacles": 1,
            "potentially_blocked": 1,
            "requires_review": 0,
            "no_obstruction_detected": 0,
            "total_review_alerts": 0
        }
    }

    analysis_mock.return_value = expected_results

    response = upload_image(image_bytes)

    assert response.status_code == 201

    result = response.json()

    assert result["analysis_results"] == expected_results

    assert result["annotated_image_url"] == (
        "/inspection-images/test_inspection.jpg"
    )

    analysis_mock.assert_called_once()
    database_mock.assert_called_once()

    assert (
        database_mock.call_args.kwargs["analysis_results"]
        == expected_results
    )


def test_ai_returns_empty_detection_results(setup_analysis):

    analysis_mock, database_mock, image_bytes = setup_analysis

    analysis_mock.return_value = {
        "analysis_status": "completed",
        "image_width": 100,
        "image_height": 100,
        "overall_status": "Requires Review",
        "annotated_filename": "test_inspection.jpg",
        "requires_manual_review": True,
        "safety_analysis": [],
        "review_alerts": [
            {
                "alert_type": "No Safety Objects Detected",
                "status": "Requires Review",
                "reason": "No safety objects were detected."
            }
        ],
        "inspection_summary": {
            "total_safety_objects": 0,
            "total_obstacles": 0,
            "potentially_blocked": 0,
            "requires_review": 0,
            "no_obstruction_detected": 0,
            "total_review_alerts": 1
        }
    }

    response = upload_image(image_bytes)

    assert response.status_code == 201

    result = response.json()["analysis_results"]

    assert result["safety_analysis"] == []

    assert result["overall_status"] == "Requires Review"

    assert result["requires_manual_review"] is True

    assert result["inspection_summary"]["total_safety_objects"] == 0

    assert result["review_alerts"][0]["alert_type"] == (
        "No Safety Objects Detected"
    )

    database_mock.assert_called_once()


def test_ai_pipeline_failure(setup_analysis):

    analysis_mock, database_mock, image_bytes = setup_analysis

    analysis_mock.side_effect = RuntimeError(
        "Simulated AI pipeline failure"
    )

    response = upload_image(image_bytes)

    assert response.status_code == 500

    assert response.json()["detail"] == (
        "AI image analysis failed"
    )

    analysis_mock.assert_called_once()

    database_mock.assert_not_called()
