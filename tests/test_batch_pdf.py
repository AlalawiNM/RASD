"""Combined PDF and persistence tests; Gemini and MySQL are mocked."""
from unittest.mock import MagicMock
from pathlib import Path
import re

from PIL import Image
from fastapi.testclient import TestClient
import pytest

from ai.report_generation import batch_report as br
from backend import main, pdf_generator
from backend.pdf_generator import generate_batch_pdf
from test_batch_report import batch, mock_gemini


@pytest.fixture
def evidence(batch, tmp_path, monkeypatch, mock_gemini):
    output = tmp_path / 'evidence'; output.mkdir()
    reports = tmp_path / 'reports'
    for i in batch['images']:
        name = Path(i['stored_filename']).stem + '_inspection.jpg'
        Image.new('RGB', (100, 80), 'white').save(output / name)
    monkeypatch.setattr(main, 'INSPECTION_OUTPUT_DIR', output)
    monkeypatch.setattr(pdf_generator, 'REPORTS_DIR', reports)
    monkeypatch.setattr(main, 'get_inspection_images', lambda _: batch)
    connection = MagicMock()
    monkeypatch.setattr(main, 'get_connection', lambda: connection)
    return output, reports, connection, mock_gemini


def test_pdf_contains_separate_pages_for_each_image(batch, evidence):
    output, reports, _, _ = evidence
    report = br.generate_batch_report(br.build_batch_input(batch))
    pdf = generate_batch_pdf(42, report, output)
    data = pdf.read_bytes()
    assert data.startswith(b'%PDF-')
    assert len(re.findall(rb'/Type\s*/Page\b', data)) >= 3
    assert pdf == reports / 'inspection_42_report.pdf'
    assert not list(reports.glob('*.tmp'))


def test_publish_saves_one_report_and_download_uses_cache(evidence):
    _, reports, connection, gemini = evidence
    client = TestClient(main.app)
    base = '/api/inspections/42/report/batch'
    assert client.get(base + '/pdf').status_code == 404
    gemini.assert_not_called()
    response = client.post(base + '/publish')
    assert response.status_code == 200, response.text
    sql, params = connection.cursor.return_value.execute.call_args.args
    assert 'ON DUPLICATE KEY UPDATE' in sql
    assert params[:4] == (42, 1, 'Potentially Blocked', 'reports/inspection_42_report.pdf')
    connection.commit.assert_called_once()
    assert (reports / 'inspection_42_report.json').exists()
    pdf = client.get(base + '/pdf')
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF-')
    assert pdf.headers['content-type'] == 'application/pdf'
    connection.commit.assert_called_once()  # GET is read-only for MySQL
    assert client.post(base + '/publish').status_code == 200
    gemini.assert_called_once()


def test_pdf_failure_does_not_register_report(evidence, monkeypatch):
    _, reports, connection, gemini = evidence
    def fail(*args): raise OSError('mock PDF failure')
    monkeypatch.setattr(main, 'generate_batch_pdf', fail)
    response = TestClient(main.app).post('/api/inspections/42/report/batch/publish')
    assert response.status_code == 500
    connection.commit.assert_not_called()
    assert (reports / 'inspection_42_report.json').exists()  # retry reuses narrative
    gemini.assert_called_once()


def test_database_failure_rolls_back_and_can_retry(evidence):
    _, _, connection, gemini = evidence
    connection.cursor.return_value.execute.side_effect = main.mysql.connector.Error('mock database failure')
    client = TestClient(main.app)
    url = '/api/inspections/42/report/batch/publish'
    assert client.post(url).status_code == 500
    connection.rollback.assert_called_once()
    connection.cursor.return_value.execute.side_effect = None
    assert client.post(url).status_code == 200
    gemini.assert_called_once()
