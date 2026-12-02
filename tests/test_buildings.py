
"""Unit tests for RASD building management."""

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_create_building(mocker):

    connection = mocker.MagicMock()
    cursor = connection.cursor.return_value
    cursor.lastrowid = 100

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    response = client.post(
        "/api/buildings",
        json={
            "building_name": "Unit Test Building",
            "building_type": "Hospital",
            "building_address": "Jeddah"
        }
    )

    assert response.status_code == 201
    assert response.json()["building_id"] == 100

    cursor.execute.assert_called_once()
    connection.commit.assert_called_once()
    connection.close.assert_called_once()


def test_get_buildings(mocker):

    connection = mocker.MagicMock()
    cursor = connection.cursor.return_value

    cursor.fetchall.return_value = [
        {
            "building_id": 100,
            "building_name": "Unit Test Building",
            "building_type": "Hospital",
            "building_address": "Jeddah",
            "zone_count": 2
        }
    ]

    mocker.patch(
        "backend.main.get_connection",
        return_value=connection
    )

    response = client.get("/api/buildings")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["building_id"] == 100
    assert response.json()[0]["zone_count"] == 2

    cursor.execute.assert_called_once()
    connection.close.assert_called_once()


def test_create_building_with_blank_name(mocker):

    connection_mock = mocker.patch(
        "backend.main.get_connection"
    )

    response = client.post(
        "/api/buildings",
        json={
            "building_name": "   ",
            "building_type": "Hospital",
            "building_address": "Jeddah"
        }
    )

    assert response.status_code == 400

    assert response.json()["detail"] == (
        "Building fields cannot be empty"
    )

    connection_mock.assert_not_called()
