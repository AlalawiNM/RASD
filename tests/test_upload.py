
"""Unit tests for RASD image upload."""

from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def create_test_image(image_format="JPEG"):

    image = Image.new(
        "RGB",
        (100, 100),
        color="white"
    )

    buffer = BytesIO()
    image.save(buffer, format=image_format)

    return buffer.getvalue()


def test_upload_valid_image(mocker, tmp_path):

    connection = mocker.MagicMock()
    cursor = connection.cursor.return_value
    cursor.fetchone.return_value = (4,)

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    mocker.patch(
        "backend.main.UPLOAD_DIR",
        tmp_path
    )

    analysis_mock = mocker.patch(
        "backend.main.run_inspection",
        return_value={
            "analysis_status": "completed",
            "image_width": 100,
            "image_height": 100,
            "overall_status": "Requires Review",
            "annotated_filename": "test_inspection.jpg",
            "safety_analysis": [],
            "inspection_summary": {
                "total_safety_objects": 0,
                "total_obstacles": 0,
                "potentially_blocked": 0,
                "requires_review": 0,
                "no_obstruction_detected": 0,
                "total_review_alerts": 1
            }
        }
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

    image_bytes = create_test_image()

    response = client.post(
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

    assert response.status_code == 201

    result = response.json()

    assert result["upload_status"] == "success"
    assert result["inspection_id"] == 100
    assert result["image_id"] == 200
    assert result["analysis_id"] == 300
    assert result["analysis_status"] == "completed"

    analysis_mock.assert_called_once()
    database_mock.assert_called_once()

    saved_image = tmp_path / result["stored_filename"]

    assert saved_image.is_file()
    assert saved_image.read_bytes() == image_bytes

    assert analysis_mock.call_args.args[0] == saved_image

    assert database_mock.call_args.kwargs["building_id"] == 2
    assert database_mock.call_args.kwargs["zone_id"] == 4


def test_upload_invalid_image(mocker):

    connection = mocker.MagicMock()

    connection.cursor.return_value.fetchone.return_value = (4,)

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    analysis_mock = mocker.patch(
        "backend.main.run_inspection"
    )

    database_mock = mocker.patch(
        "backend.main.save_inspection"
    )

    response = client.post(
        "/api/upload",
        data={
            "building_id": 2,
            "zone_id": 4
        },
        files={
            "image": (
                "test.txt",
                b"This is not an image",
                "text/plain"
            )
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid image file"

    analysis_mock.assert_not_called()
    database_mock.assert_not_called()


def test_upload_invalid_building_zone(mocker):

    connection = mocker.MagicMock()

    connection.cursor.return_value.fetchone.return_value = None

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    analysis_mock = mocker.patch(
        "backend.main.run_inspection"
    )

    database_mock = mocker.patch(
        "backend.main.save_inspection"
    )

    response = client.post(
        "/api/upload",
        data={
            "building_id": 1,
            "zone_id": 4
        },
        files={
            "image": (
                "test.jpg",
                create_test_image(),
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid building or zone"

    analysis_mock.assert_not_called()
    database_mock.assert_not_called()


def test_upload_oversized_image(mocker):

    connection = mocker.MagicMock()

    connection.cursor.return_value.fetchone.return_value = (4,)

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    analysis_mock = mocker.patch(
        "backend.main.run_inspection"
    )

    database_mock = mocker.patch(
        "backend.main.save_inspection"
    )

    oversized_content = b"x" * (20 * 1024 * 1024 + 1)

    response = client.post(
        "/api/upload",
        data={
            "building_id": 2,
            "zone_id": 4
        },
        files={
            "image": (
                "large.jpg",
                oversized_content,
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Image exceeds 20 MB"

    analysis_mock.assert_not_called()
    database_mock.assert_not_called()
