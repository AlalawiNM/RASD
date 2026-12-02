"""Database transaction unit tests; no actual MySQL connection required."""
from unittest.mock import MagicMock, PropertyMock
import pytest
from backend.inspection_repository import save_inspection, save_inspection_batch


def make_image(name, status="Requires Review"):
    return {"filename": name, "analysis_results": {
        "image_name": name, "analysis_status": "completed", "overall_status": status,
        "inspection_summary": {"total_safety_objects": 1, "total_obstacles": 0,
            "potentially_blocked": 0, "requires_review": 1, "total_review_alerts": 0},
        "safety_analysis": [{"detected_class": "exit_sign", "status": status,
                              "confidence_score": 0.9}], "review_alerts": []}}


def connection_with_ids(ids):
    conn = MagicMock()
    cursor = conn.cursor.return_value
    cursor.fetchall.return_value = [{"inspector_id": 1}]
    cursor.fetchone.return_value = {"zone_id": 4}
    type(cursor).lastrowid = PropertyMock(side_effect=ids)
    return conn, cursor


def inserts(cursor, table):
    return [call.args[1] for call in cursor.execute.call_args_list
            if f"INSERT INTO {table} " in " ".join(call.args[0].split())]


def test_multiple_images_share_one_inspection():
    conn, cursor = connection_with_ids([10, 20, 30, 21, 31])
    result = save_inspection_batch(conn, 2, 4, [make_image("a.jpg"), make_image("b.png")])
    assert result["inspection_id"] == 10
    assert result["image_count"] == 2
    assert len(inserts(cursor, "Inspection")) == 1
    assert inserts(cursor, "Images") == [(10, 4, "uploads/a.jpg"), (10, 4, "uploads/b.png")]
    assert [args[0] for args in inserts(cursor, "AI_Analysis")] == [20, 21]
    assert result["images"][1]["analysis_id"] == 31
    conn.commit.assert_called_once()
    conn.rollback.assert_not_called()
    cursor.close.assert_called_once()


def test_single_image_keeps_original_response():
    conn, _ = connection_with_ids([10, 20, 30])
    result = save_inspection(conn, 2, 4, "a.jpg", make_image("a.jpg")["analysis_results"])
    assert result == {"database_status": "saved", "inspection_id": 10, "image_id": 20,
                      "analysis_id": 30, "inspector_id": 1}


def test_failure_rolls_back_entire_batch():
    conn, cursor = connection_with_ids([10, 20, 30, 21])
    def fail_second_analysis(sql, args):
        if "INSERT INTO AI_Analysis" in sql and args[0] == 21:
            raise RuntimeError("simulated database write failure")
    cursor.execute.side_effect = fail_second_analysis
    with pytest.raises(RuntimeError):
        save_inspection_batch(conn, 2, 4, [make_image("a.jpg"), make_image("b.jpg")])
    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()
    cursor.close.assert_called_once()


def test_invalid_zone_does_not_write():
    conn, cursor = connection_with_ids([])
    cursor.fetchone.return_value = None
    with pytest.raises(ValueError, match="Invalid building or zone"):
        save_inspection_batch(conn, 2, 4, [make_image("a.jpg")])
    assert not inserts(cursor, "Inspection")
    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()


@pytest.mark.parametrize("images", [[], [make_image("a.jpg"), make_image("a.jpg")],
                                   [make_image("../a.jpg")]])
def test_invalid_batches_rejected_before_transaction(images):
    conn = MagicMock()
    with pytest.raises(ValueError):
        save_inspection_batch(conn, 2, 4, images)
    conn.start_transaction.assert_not_called()
