from report_generation.report_schema import InspectionInput, ReportContent


def test_input_accepts_partial_data_and_extra_cv_fields():
    data = {
        "inspection": {"building_name": "Building A", "zone": "Floor 2"},
        "findings": [
            {"class_name": "fire_extinguisher", "status": "detected", "confidence": 0.9}
        ],
        "cv_run_id": "run-123"
    }
    parsed = InspectionInput.model_validate(data)
    assert parsed.inspection.building_name == "Building A"
    assert parsed.findings[0].confidence == 0.9


def test_report_schema_requires_core_sections():
    content = ReportContent(
        executive_summary="One extinguisher was detected.",
        overall_status="Review Required",
        findings=[],
        alerts_and_limitations=[],
        conclusion="Inspector review is required."
    )
    assert content.inspector_review_required is True
