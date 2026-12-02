"""History aggregation checks using real saved JSON and mocked database/API."""
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from backend import main, pdf_generator
from ai.report_generation import batch_report as br
from test_batch_report import batch, mock_gemini


@pytest.fixture
def history(batch, tmp_path, monkeypatch):
    output = tmp_path / 'output'; output.mkdir()
    uploads = tmp_path / 'uploads'; uploads.mkdir()
    reports = tmp_path / 'reports'; reports.mkdir()
    rows = []
    for item in batch['images']:
        filename = item['stored_filename']
        stem = Path(filename).stem
        analysis = item['analysis_results']
        analysis['annotated_filename'] = f'{stem}_inspection.jpg'
        (output / f'{stem}_inspection.json').write_text(json.dumps(analysis))
        (output / analysis['annotated_filename']).write_bytes(b'annotation')
        (uploads / filename).write_bytes(b'original')
        rows.append({**batch['inspection'], 'inspection_date': '2026-12-01 12:00:00',
            'inspection_status': 'Completed', 'building_id': 1, 'building_type': 'Hospital',
            'building_address': 'Test address', 'inspector_name': 'Test Inspector',
            'zone_id': 2, 'floor_number': 0, 'image_id': item['image_id'],
            'image_path': f'uploads/{filename}', 'analysis_id': item['analysis_id'],
            'safety_status': analysis['overall_status'], 'report_id': None, 'report_file': None})
    connection = MagicMock()
    connection.cursor.return_value.fetchall.side_effect = lambda: rows
    monkeypatch.setattr(main, 'get_connection', lambda: connection)
    monkeypatch.setattr(main, 'INSPECTION_OUTPUT_DIR', output)
    monkeypatch.setattr(main, 'UPLOAD_DIR', uploads)
    monkeypatch.setattr(pdf_generator, 'REPORTS_DIR', reports)
    return TestClient(main.app), rows, output, reports, connection


def test_batch_counted_once_and_keeps_zone(history):
    client, _, _, _, connection = history
    data = client.get('/api/inspections').json()
    assert data['total'] == 1
    row = data['inspections'][0]
    assert row['image_count'] == 2 and row['zone_id'] == 2
    assert row['safety_status'] == 'Potentially Blocked'
    assert row['analysis_available'] and not row['report_available']
    connection.commit.assert_not_called()


def test_saved_detail_returns_each_image(history):
    client, rows, _, _, connection = history
    response = client.get('/api/inspections/42/history-detail')
    assert response.status_code == 200
    data = response.json()
    assert data['history']['image_count'] == 2
    assert [i['image_id'] for i in data['images']] == [r['image_id'] for r in rows]
    assert data['inspection_summary']['total_safety_objects'] == 2
    assert data['count_basis'] == 'image_observations_not_unique_objects'
    connection.commit.assert_not_called()


def test_single_image_history_compatible(history):
    client, rows, *_ = history
    rows.pop()
    row = client.get('/api/inspections').json()['inspections'][0]
    assert row['image_count'] == 1 and row['analysis_available']
    assert row['safety_status'] == 'Requires Review'
    assert client.get('/api/inspections/42/history-detail').json()['image_count'] == 1


@pytest.mark.parametrize('issue', ['zone', 'duplicate', 'missing'])
def test_incomplete_batch_not_presented_as_valid(history, issue):
    client, rows, output, *_ = history
    if issue == 'zone': rows[1]['zone_id'] = 999
    elif issue == 'duplicate': rows.append(rows[0].copy())
    else: (output / (Path(rows[1]['image_path']).stem + '_inspection.json')).unlink()
    row = client.get('/api/inspections').json()['inspections'][0]
    assert row['image_count'] == 2 and not row['analysis_available']
    assert row['safety_status'] == 'Not assessed'
    assert client.get('/api/inspections/42/history-detail').status_code in (404, 409)


def test_report_availability_and_stale_evidence(history, mock_gemini):
    client, rows, output, reports, connection = history
    evidence = client.get('/api/inspections/42/history-detail').json()
    report = br.generate_batch_report(br.build_batch_input(evidence))
    pdf_generator.save_report_json(42, report)
    row = client.get('/api/inspections').json()['inspections'][0]
    assert row['report_state'] == 'Incomplete' and not row['report_available']
    for r in rows: r.update(report_id=7, report_file='reports/inspection_42_report.pdf')
    (reports / 'inspection_42_report.pdf').write_bytes(b'%PDF-1.4')
    row = client.get('/api/inspections').json()['inspections'][0]
    assert row['report_state'] == 'Ready' and row['pdf_available']
    path = output / (Path(rows[0]['image_path']).stem + '_inspection.json')
    a = json.loads(path.read_text()); a['safety_analysis'][0]['confidence_score'] = .5
    path.write_text(json.dumps(a))
    row = client.get('/api/inspections').json()['inspections'][0]
    assert row['analysis_available'] and not row['report_available'] and not row['pdf_available']
    mock_gemini.assert_called_once()
    connection.commit.assert_not_called()
