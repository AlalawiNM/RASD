"""Validate the single-image schema used by existing reports and batch inputs."""
import pytest
from pydantic import ValidationError
from ai.report_generation.report_schema import InspectionInput, ReportContent


def test_input_accepts_cv_data_and_extra_fields():
    data = {
        'inspection': {'building_name': 'Building A', 'zone': 'Floor 2'},
        'analysis_status': 'completed', 'image_name': 'test.jpg',
        'image_width': 640, 'image_height': 480, 'overall_status': 'Requires Review',
        'safety_analysis': [{'detected_class': 'fire_extinguisher', 'confidence_score': .9,
            'bbox_x': 100, 'bbox_y': 120, 'bbox_width': 80, 'bbox_height': 150,
            'status': 'Requires Review', 'status_reason': 'Verify accessibility.',
            'significant_obstacles': [{'obstacle_class': 'chair'}]}],
        'review_alerts': [], 'inspection_summary': {'total_safety_objects': 1,
            'total_obstacles': 1, 'potentially_blocked': 0, 'requires_review': 1,
            'no_obstruction_detected': 0, 'total_review_alerts': 0},
        'requires_manual_review': True, 'cv_run_id': 'run-123',
    }
    parsed = InspectionInput.model_validate(data)
    assert parsed.inspection.building_name == 'Building A'
    assert parsed.safety_analysis[0].confidence_score == .9
    assert parsed.model_extra['cv_run_id'] == 'run-123'
    assert parsed.safety_analysis[0].model_extra['significant_obstacles'][0]['obstacle_class'] == 'chair'


def test_report_schema_requires_core_sections():
    data = {'executive_summary': 'One extinguisher was detected.', 'overall_status': 'Review Required',
            'findings': [], 'alerts_and_limitations': [], 'conclusion': 'Inspector review is required.'}
    assert ReportContent.model_validate(data).inspector_review_required is True
    for key in data:
        with pytest.raises(ValidationError):
            ReportContent.model_validate({k: v for k, v in data.items() if k != key})


def test_incomplete_legacy_input_rejected():
    with pytest.raises(ValidationError):
        InspectionInput.model_validate({'findings': [{'class_name': 'fire_extinguisher', 'confidence': .9}]})
