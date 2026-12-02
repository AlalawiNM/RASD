
"""Automated frontend tests for RASD report display."""

from io import BytesIO

from PIL import Image
from playwright.sync_api import expect


BASE_URL = "http://127.0.0.1:8000"


def create_report_data(empty=False):

    return {
        "report_status": "ready",

        "report": {
            "report_id": 100,
            "report_date": "2026-11-27T08:00:00",
            "report_file": "reports/inspection_100_report.pdf"
        },

        "inspection": {
            "inspection_id": 100,
            "building_name": "Test Hospital",
            "building_type": "Hospital",
            "building_address": "Jeddah",
            "zone_name": "Emergency Exit Area",
            "floor_number": 1,
            "inspection_date": "2026-11-27T08:00:00",
            "inspection_status": "Completed",
            "inspector_name": "Test Inspector"
        },

        "analysis_results": {
            "overall_status": (
                "Requires Review"
                if empty else "Potentially Blocked"
            ),

            "requires_manual_review": True,
            "image_width": 100,
            "image_height": 100,
            "obstacles": [] if empty else [
                {"detected_class": "chair", "confidence_score": 0.85,
                 "bbox_x": 25, "bbox_y": 55, "bbox_width": 25, "bbox_height": 30}
            ],
            "conflicting_detections": [],

            "inspection_summary": {
                "total_safety_objects": 0 if empty else 1,
                "total_obstacles": 0 if empty else 1,
                "potentially_blocked": 0 if empty else 1,
                "requires_review": 0,
                "no_obstruction_detected": 0,
                "total_review_alerts": 1 if empty else 0
            },

            "safety_analysis": [] if empty else [
                {
                    "detected_class": "fire_extinguisher",
                    "confidence_score": 0.95,
                    "bbox_x": 10, "bbox_y": 20,
                    "bbox_width": 30, "bbox_height": 40,
                    "access_region": {
                        "bbox_x": 5, "bbox_y": 30,
                        "bbox_width": 50, "bbox_height": 65
                    },
                    "status": "Potentially Blocked",
                    "status_reason": "Estimated access overlap.",
                    "significant_obstacles": [
                        {
                            "obstacle_class": "chair"
                        }
                    ]
                }
            ],

            "review_alerts": [
                {
                    "alert_type": "No Safety Objects Detected",
                    "status": "Requires Review",
                    "reason": "No safety objects were detected."
                }
            ] if empty else []
        },

        "annotated_image_url": "/inspection-images/unit_test.jpg",

        "generated_report": {
            "content": {

                "executive_summary": (
                    "No safety objects were detected."
                    if empty else
                    "Potential obstruction was detected."
                ),

                "overall_status": "Review Required",

                "findings": [] if empty else [
                    {
                        "finding_id": "FIND-01",
                        "title": "Fire Extinguisher Assessment",
                        "observed_result": "Potentially blocked.",
                        "interpretation": "Possible obstruction.",
                        "recommendation": "Conduct on-site inspection.",
                        "confidence_note": "95% detection confidence.",
                        "requires_manual_review": True
                    }
                ],

                "alerts_and_limitations": [
                    "Manual verification is required."
                ],

                "conclusion": "On-site verification is required.",

                "inspector_review_required": True
            }
        }
    }


def mock_report_response(page, empty=False):

    data = create_report_data(empty)

    page.route(
        "**/api/inspections/100/report",
        lambda route: route.fulfill(
            status=200,
            json=data
        )
    )

    image = Image.new("RGB", (100, 100), "white")

    buffer = BytesIO()
    image.save(buffer, format="JPEG")

    image_bytes = buffer.getvalue()

    original = BytesIO()
    image.save(original, format="PNG")
    page.route(
        "**/api/inspections/100/image",
        lambda route: route.fulfill(
            status=200, content_type="image/png", body=original.getvalue()
        )
    )

    page.route(
        "**/inspection-images/unit_test.jpg",
        lambda route: route.fulfill(
            status=200,
            content_type="image/jpeg",
            body=image_bytes
        )
    )


def test_display_detection_results(page):

    mock_report_response(page)

    page.goto(
        f"{BASE_URL}/report.html?inspection_id=100"
    )

    expect(
        page.locator("#reportBuildingName")
    ).to_have_text("Test Hospital")

    expect(
        page.locator("#reportTotalDetections")
    ).to_have_text("1")

    expect(
        page.locator("#reportTotalHazards")
    ).to_have_text("1")

    expect(
        page.locator("#reportDetectionStatus")
    ).to_have_text("Potentially Blocked")

    expect(
        page.locator("#reportFindingsContainer")
    ).to_contain_text("Fire Extinguisher")

    expect(
        page.locator("#reportFindingsContainer")
    ).to_contain_text("95.00%")

    expect(
        page.locator("#reportFindingsContainer")
    ).to_contain_text("chair")

    expect(page.locator(".iv-viewer")).to_be_visible()
    expect(page.locator(".iv-photo")).to_be_visible()
    expect(page.locator(".iv-box:not(.iv-obstacle):not(.iv-conflict)")).to_have_count(1)
    expect(page.locator(".iv-box.iv-obstacle")).to_have_count(1)

    expect(
        page.locator("#reportFindingsContainer")
    ).to_contain_text("Possible obstruction.")

    expect(
        page.locator("#reportFindingsContainer")
    ).to_contain_text("Conduct on-site inspection.")

    expect(
        page.locator("#downloadReportBtn")
    ).to_be_enabled()

    expect(
        page.locator("#printReportBtn")
    ).to_be_enabled()


def test_display_empty_detection_results(page):

    mock_report_response(page, empty=True)

    page.goto(
        f"{BASE_URL}/report.html?inspection_id=100"
    )

    expect(
        page.locator("#reportTotalDetections")
    ).to_have_text("0")

    expect(
        page.locator("#reportTotalHazards")
    ).to_have_text("0")

    expect(
        page.locator("#reportDetectionStatus")
    ).to_have_text("Requires Review")

    expect(
        page.locator("#reportFindingsContainer")
    ).to_contain_text("No object-level findings")

    expect(
        page.locator("#reportFindingsContainer")
    ).to_contain_text("Non-detection does not establish safety or physical absence.")

    expect(page.locator("#reportAlertsSection")).to_be_visible()
    expect(
        page.locator("#reportAlertsContainer")
    ).to_contain_text("No Safety Objects Detected")
    expect(
        page.locator("#reportAlertsContainer")
    ).to_contain_text("Obtain additional visual evidence or inspect the area on site.")
    expect(page.locator("#reportReviewTitle")).to_have_text("Inspector Verification Required")
    expect(page.locator(".iv-viewer")).to_be_visible()
    expect(page.locator(".iv-box")).to_have_count(0)


def test_display_report_loading_failure(page):

    page.route(
        "**/api/inspections/999999/report",
        lambda route: route.fulfill(
            status=404,
            json={
                "detail": "Inspection results not found"
            }
        )
    )

    page.goto(
        f"{BASE_URL}/report.html?inspection_id=999999"
    )

    expect(
        page.locator("#reportNoticeTitle")
    ).to_have_text("Unable to Load Report")

    expect(
        page.locator("#reportNoticeText")
    ).to_have_text("Inspection results not found")

    expect(
        page.locator("#reportStatus")
    ).to_have_text("Unavailable")

    expect(
        page.locator("#downloadReportBtn")
    ).to_be_disabled()

    expect(
        page.locator("#printReportBtn")
    ).to_be_disabled()
