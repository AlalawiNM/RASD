"""Combined report tests: no live Gemini, database, or model inference."""
from copy import deepcopy
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from ai.report_generation import batch_report as br
from ai.report_generation.report_generator import ReportGenerationError
from backend import main, pdf_generator


@pytest.fixture
def batch():
    images = []
    for n, status in enumerate(['Requires Review', 'Potentially Blocked'], 1):
        filename = f'{n:032x}.jpg'
        images.append({'image_id': n + 10, 'analysis_id': n + 20, 'stored_filename': filename,
            'analysis_results': {'analysis_status': 'completed', 'image_name': filename,
                'image_width': 100, 'image_height': 80, 'overall_status': status,
                'requires_manual_review': True,
                'safety_analysis': [{'detected_class': 'fire_hose', 'confidence_score': .8+n*.01,
                    'bbox_x': n, 'bbox_y': 2, 'bbox_width': 10, 'bbox_height': 20,
                    'status': status, 'status_reason': 'Verify access.',
                    'significant_obstacles': [{'obstacle_class': 'chair'}]}],
                'review_alerts': [{'alert_type': 'Review access', 'status': 'Requires Review', 'reason': 'Check clearance.'}],
                'inspection_summary': {'total_safety_objects': 1, 'total_obstacles': 1,
                    'potentially_blocked': int(n == 2), 'requires_review': int(n == 1),
                    'no_obstruction_detected': 0, 'total_review_alerts': 1}}})
    return {'inspection': {'inspection_id': 42, 'building_name': 'Test', 'zone_name': 'Hall'},
            'images': images, 'image_count': 2, 'overall_status': 'Potentially Blocked',
            'requires_manual_review': True, 'inspection_summary': {'total_safety_objects': 2,
                'total_obstacles': 2, 'potentially_blocked': 1, 'requires_review': 1,
                'no_obstruction_detected': 0, 'total_review_alerts': 2}}


def advice(findings, alerts, *_):
    return br.BatchNarrative(findings=[br.FindingAdvice(finding_id=f['finding_id'],
        interpretation='Accessibility is unverified.', recommendation='Verify access on site.') for f in findings],
        alerts=[br.AlertAdvice(alert_id=a['alert_id'], recommendation='Check clearance.') for a in alerts])


@pytest.fixture
def mock_gemini(monkeypatch):
    call = MagicMock(side_effect=advice)
    monkeypatch.setattr(br, '_request_narrative', call)
    return call


def test_combined_report_preserves_image_identity_and_cv_facts(batch, mock_gemini):
    source = br.build_batch_input(batch)
    report = br.generate_batch_report(source, model='test-model')
    findings = report['content']['findings']
    assert [f['image_id'] for f in findings] == [12, 11]
    assert findings[0]['finding_id'] == 'IMG-02-F-001'
    assert findings[0]['confidence_note'] == 'Detection confidence: 82.00%.'
    assert findings[0]['evidence']['bbox_x'] == 2
    assert findings[0]['evidence']['significant_obstacles'][0]['obstacle_class'] == 'chair'
    assert len(report['content']['alerts']) == 2
    assert report['content']['overall_status'] == 'Potential Hazards Identified'
    assert report['source_data']['count_basis'] == 'image_observations_not_unique_objects'
    mock_gemini.assert_called_once()


@pytest.mark.parametrize('problem', ['missing', 'duplicate', 'unknown', 'alert'])
def test_rejects_unmatched_narrative_ids(batch, monkeypatch, problem):
    def invalid(findings, alerts, *args):
        result = advice(findings, alerts)
        if problem == 'missing': result.findings.pop()
        elif problem == 'duplicate': result.findings.append(result.findings[0])
        elif problem == 'unknown': result.findings[0].finding_id = 'invented'
        else: result.alerts.pop()
        return result
    monkeypatch.setattr(br, '_request_narrative', invalid)
    with pytest.raises(ReportGenerationError):
        br.generate_batch_report(br.build_batch_input(batch))


def test_no_findings_requires_review(batch, mock_gemini):
    for image in batch['images']:
        a = image['analysis_results']; a['safety_analysis'] = []; a['review_alerts'] = []
        a['overall_status'] = 'Requires Review'; a['inspection_summary'].update(total_safety_objects=0, potentially_blocked=0, requires_review=0, total_review_alerts=0)
    batch['overall_status'] = 'Requires Review'
    batch['inspection_summary'].update(total_safety_objects=0, potentially_blocked=0, requires_review=0, total_review_alerts=0)
    report = br.generate_batch_report(br.build_batch_input(batch))
    assert report['content']['overall_status'] == 'Insufficient Evidence'
    assert report['content']['inspector_review_required']
    assert report['content']['findings'] == []
    mock_gemini.assert_not_called()


@pytest.fixture
def api(batch, monkeypatch, tmp_path, mock_gemini):
    monkeypatch.setattr(main, 'get_inspection_images', lambda _: batch)
    monkeypatch.setattr(pdf_generator, 'REPORTS_DIR', tmp_path)
    return TestClient(main.app), mock_gemini


URL = '/api/inspections/42/report/batch'


def test_api_get_does_not_generate_and_post_reuses_cache(api):
    client, gemini = api
    assert client.get(URL).status_code == 404
    gemini.assert_not_called()
    response = client.post(URL)
    assert response.status_code == 200, response.text
    assert client.get(URL).json() == response.json()
    assert client.post(URL).json() == response.json()
    gemini.assert_called_once()


def test_api_rejects_changed_saved_evidence(api, batch):
    client, gemini = api
    assert client.post(URL).status_code == 200
    batch['images'][0]['analysis_results']['safety_analysis'][0]['confidence_score'] = .2
    assert client.post(URL).status_code == 409
    gemini.assert_called_once()


def test_api_generation_failure_does_not_cache(api, tmp_path):
    client, gemini = api
    gemini.side_effect = RuntimeError('mock failure')
    assert client.post(URL).status_code == 502
    assert not list(tmp_path.iterdir())
    assert client.get(URL).status_code == 404


def test_single_image_uses_existing_endpoint(api, batch):
    client, gemini = api
    batch['image_count'] = 1; batch['images'].pop()
    assert client.post(URL).status_code == 409
    gemini.assert_not_called()
