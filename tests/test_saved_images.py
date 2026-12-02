"""Saved evidence tests use a mocked DB and temporary files."""
import json
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from backend.images import read_saved_images


@pytest.fixture
def saved(tmp_path):
    connection = MagicMock()
    rows = []
    for i, status in enumerate(['Requires Review', 'Potentially Blocked'], 1):
        name = f'{i:032x}.jpg'
        annotation = f'{i:032x}_inspection.jpg'
        rows.append({'inspection_id': 42, 'image_id': i, 'analysis_id': i + 10,
                     'zone_id': 5, 'building_id': 3, 'image_path': 'uploads/' + name,
                     'safety_status': status})
        data = {'image_name': name, 'annotated_filename': annotation,
                'analysis_status': 'completed', 'overall_status': status,
                'image_width': 30, 'image_height': 20,
                'safety_analysis': [{'detected_class': 'fire_hose', 'status': status}],
                'review_alerts': [], 'requires_manual_review': True,
                'inspection_summary': {'total_safety_objects': 1, 'total_obstacles': 1,
                                       'potentially_blocked': int(i == 2), 'requires_review': int(i == 1),
                                       'no_obstruction_detected': 0, 'total_review_alerts': 0}}
        (tmp_path / f'{i:032x}_inspection.json').write_text(json.dumps(data))
        (tmp_path / annotation).write_bytes(b'annotation')
        (tmp_path / name).write_bytes(b'original')
    connection.cursor.return_value.fetchall.return_value = rows
    return connection, rows, tmp_path


def retrieve(saved):
    connection, _, directory = saved
    return read_saved_images(connection, 42, directory, directory)


def test_multi_image_evidence(saved):
    data = retrieve(saved)
    assert data['image_count'] == 2
    assert [i['image_id'] for i in data['images']] == [1, 2]
    assert data['images'][1]['original_image_url'] == '/api/inspections/42/images/2/image'
    assert data['images'][0]['original_image_available'] is True
    assert data['inspection_summary']['total_safety_objects'] == 2
    assert data['count_basis'] == 'image_observations_not_unique_objects'
    assert data['overall_status'] == 'Potentially Blocked'
    assert data['requires_manual_review'] is True
    saved[0].cursor.return_value.close.assert_called_once()


def test_single_image_compatibility(saved):
    saved[1].pop()
    data = retrieve(saved)
    assert data['image_count'] == 1
    assert data['overall_status'] == 'Requires Review'


@pytest.mark.parametrize('problem', ['zone', 'duplicate', 'missing_analysis', 'filename', 'status'])
def test_inconsistent_records(saved, problem):
    rows = saved[1]
    if problem == 'zone': rows[1]['zone_id'] = 9
    elif problem == 'duplicate': rows[1]['image_id'] = rows[0]['image_id']
    elif problem == 'missing_analysis': rows[1]['analysis_id'] = None
    elif problem == 'filename': rows[1]['image_path'] = 'demo.jpg'
    else: rows[1]['safety_status'] = 'Requires Review'
    with pytest.raises(HTTPException) as error:
        retrieve(saved)
    assert error.value.status_code == 409


def test_missing_saved_evidence(saved):
    (saved[2] / f'{2:032x}_inspection.json').unlink()
    with pytest.raises(HTTPException) as error:
        retrieve(saved)
    assert error.value.status_code == 404


def test_missing_original_does_not_hide_saved_analysis(saved):
    (saved[2] / f'{2:032x}.jpg').unlink()
    assert retrieve(saved)['images'][1]['original_image_available'] is False


def test_unknown_inspection(saved):
    saved[1].clear()
    with pytest.raises(HTTPException) as error:
        retrieve(saved)
    assert error.value.status_code == 404
