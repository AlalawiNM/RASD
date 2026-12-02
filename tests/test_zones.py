
"""Unit tests for RASD zone management."""

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_create_zone(mocker):

    connection = mocker.MagicMock()
    cursor = connection.cursor.return_value

    cursor.fetchone.return_value = (100,)
    cursor.lastrowid = 200

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    response = client.post(
        "/api/buildings/100/zones",
        json={
            "zone_name": "Emergency Exit Area",
            "floor_number": 1
        }
    )

    assert response.status_code == 201
    assert response.json()["zone_id"] == 200

    assert cursor.execute.call_count == 2

    insert_parameters = (
        cursor.execute.call_args_list[1].args[1]
    )

    assert insert_parameters == (
        100,
        "Emergency Exit Area",
        1
    )

    connection.commit.assert_called_once()
    connection.close.assert_called_once()


def test_get_zones(mocker):

    connection = mocker.MagicMock()
    cursor = connection.cursor.return_value

    cursor.fetchall.return_value = [
        {
            "zone_id": 200,
            "zone_name": "Emergency Exit Area",
            "floor_number": 1
        }
    ]

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    response = client.get(
        "/api/buildings/100/zones"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["zone_id"] == 200
    assert response.json()[0]["floor_number"] == 1

    assert cursor.execute.call_args.args[1] == (100,)

    connection.close.assert_called_once()


def test_create_zone_for_nonexistent_building(mocker):

    connection = mocker.MagicMock()
    cursor = connection.cursor.return_value

    cursor.fetchone.return_value = None

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    response = client.post(
        "/api/buildings/999999/zones",
        json={
            "zone_name": "Test Zone",
            "floor_number": 1
        }
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Building not found"

    cursor.execute.assert_called_once()
    connection.commit.assert_not_called()
    connection.close.assert_called_once()


def test_create_zone_with_blank_name(mocker):

    connection_mock = mocker.patch(
        "backend.main.get_connection"
    )

    response = client.post(
        "/api/buildings/100/zones",
        json={
            "zone_name": "   ",
            "floor_number": 1
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Zone name cannot be empty"
    )

    connection_mock.assert_not_called()
