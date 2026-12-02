"""Exercise upload routes with mocked AI inference and DB persistence."""
from io import BytesIO
from unittest.mock import MagicMock
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from backend import main


def picture(fmt="JPEG"):
    out = BytesIO()
    Image.new("RGB", (30, 20), "white").save(out, format=fmt)
    return out.getvalue()


@pytest.fixture
def service(monkeypatch, tmp_path):
    uploads = tmp_path / "uploads"
    outputs = tmp_path / "outputs"
    uploads.mkdir()
    outputs.mkdir()
    conn = MagicMock()
    conn.cursor.return_value.fetchone.return_value = (4,)
    monkeypatch.setattr(main, "get_connection", lambda: conn)
    monkeypatch.setattr(main, "UPLOAD_DIR", uploads)
    monkeypatch.setattr(main, "INSPECTION_OUTPUT_DIR", outputs)

    def analyze(path):
        stem = path.stem
        (outputs / f"{stem}_inspection.jpg").write_bytes(b"annotation")
        (outputs / f"{stem}_inspection.json").write_text("{}")
        return {"analysis_status": "completed", "image_name": path.name,
                "image_width": 30, "image_height": 20,
                "annotated_filename": f"{stem}_inspection.jpg",
                "overall_status": "Requires Review"}

    inference = MagicMock(side_effect=analyze)
    monkeypatch.setattr(main, "run_inspection", inference)

    def store(connection, building_id, zone_id, images):
        return {"database_status": "saved", "inspection_id": 25, "inspector_id": 1,
                "images": [{"image_id": 100 + i, "analysis_id": 200 + i,
                            "stored_filename": item["filename"]} for i, item in enumerate(images)]}

    persist = MagicMock(side_effect=store)
    monkeypatch.setattr(main, "save_inspection_batch", persist)
    single = MagicMock(return_value={"database_status": "saved", "inspection_id": 26,
                                    "image_id": 102, "analysis_id": 202, "inspector_id": 1})
    monkeypatch.setattr(main, "save_inspection", single)
    return TestClient(main.app), inference, persist, single, uploads, outputs


def post(client, files):
    return client.post("/api/upload/batch", data={"building_id": 2, "zone_id": 4}, files=files)


def test_batch_upload_saves_one_inspection(service):
    client, inference, persist, single, uploads, _ = service
    response = post(client, [("images", ("a.jfif", picture(), "image/jpeg")),
                             ("images", ("b.png", picture("PNG"), "image/png"))])
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["inspection_id"] == 25 and body["image_count"] == 2
    assert len({item["image_id"] for item in body["images"]}) == 2
    assert inference.call_count == 2
    persist.assert_called_once()
    assert len(persist.call_args.args[3]) == 2
    single.assert_not_called()
    assert len(list(uploads.iterdir())) == 2


def test_invalid_second_image_is_rejected_before_inference(service):
    client, inference, persist, _, uploads, outputs = service
    result = post(client, [("images", ("a.jpg", picture(), "image/jpeg")),
                           ("images", ("b.jpg", b"invalid", "image/jpeg"))])
    assert result.status_code == 400
    assert "Image 2" in result.json()["detail"]
    inference.assert_not_called()
    persist.assert_not_called()
    assert not list(uploads.iterdir()) and not list(outputs.iterdir())


def test_failed_second_analysis_cleans_uncommitted_files(service):
    client, inference, persist, _, uploads, outputs = service
    analyze = inference.side_effect
    calls = []
    def fail_second(path):
        calls.append(path)
        result = analyze(path)
        if len(calls) == 2:
            raise RuntimeError("test failure")
        return result
    inference.side_effect = fail_second
    result = post(client, [("images", (f"{i}.jpg", picture(), "image/jpeg")) for i in range(2)])
    assert result.status_code == 500
    assert "Image 2" in result.json()["detail"]
    persist.assert_not_called()
    assert not list(uploads.iterdir()) and not list(outputs.iterdir())


def test_batch_count_limit(service, monkeypatch):
    client, inference, persist, *_ = service
    monkeypatch.setattr(main, "MAX_BATCH_IMAGES", 1)
    result = post(client, [("images", (f"{i}.jpg", picture(), "image/jpeg")) for i in range(2)])
    assert result.status_code == 400
    inference.assert_not_called()
    persist.assert_not_called()


def test_batch_total_size_limit(service, monkeypatch):
    client, inference, persist, *_ = service
    monkeypatch.setattr(main, "MAX_BATCH_BYTES", len(picture()) + 1)
    result = post(client, [("images", (f"{i}.jpg", picture(), "image/jpeg")) for i in range(2)])
    assert result.status_code == 413
    inference.assert_not_called()
    persist.assert_not_called()


def test_old_single_route_accepts_jfif(service):
    client, inference, persist, single, uploads, _ = service
    raw = picture()
    result = client.post("/api/upload", data={"building_id": 2, "zone_id": 4},
                         files={"image": ("photo.jfif", raw, "image/jpeg")})
    assert result.status_code == 201
    body = result.json()
    assert body["inspection_id"] == 26
    assert body["stored_filename"].endswith(".jpg")
    assert (uploads / body["stored_filename"]).read_bytes() == raw
    inference.assert_called_once()
    single.assert_called_once()
    persist.assert_not_called()
