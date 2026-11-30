"""Input/output schemas for RASD AI report generation.

The input schema is intentionally tolerant: the CV/backend team can map their
existing detection JSON into this normalized structure later without changing
the report-generation logic.
"""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, ConfigDict


class InspectionInfo(BaseModel):

    model_config = ConfigDict(extra="allow")

    inspection_id: Optional[str] = None
    building_name: Optional[str] = None
    building_type: Optional[str] = None
    building_location: Optional[str] = None
    floor: Optional[str] = None
    zone: Optional[str] = None
    inspection_date: Optional[str] = None
    inspector_name: Optional[str] = None


SafetyStatus = Literal[
    "Potentially Blocked",
    "Requires Review",
    "No Obstruction Detected"
]


class Finding(BaseModel):

    model_config = ConfigDict(extra="allow")

    detected_class: str

    confidence_score: float = Field(
        ge=0,
        le=1
    )

    bbox_x: float
    bbox_y: float

    bbox_width: float = Field(ge=0)
    bbox_height: float = Field(ge=0)

    status: SafetyStatus
    status_reason: str


class Alert(BaseModel):

    model_config = ConfigDict(extra="allow")

    alert_type: str
    status: str
    reason: str


class InspectionSummary(BaseModel):

    model_config = ConfigDict(extra="allow")

    total_safety_objects: int = Field(ge=0)
    total_obstacles: int = Field(ge=0)

    potentially_blocked: int = Field(ge=0)
    requires_review: int = Field(ge=0)
    no_obstruction_detected: int = Field(ge=0)

    total_review_alerts: int = Field(ge=0)


class InspectionInput(BaseModel):

    """Accept the original completed CV/spatial-analysis JSON."""

    model_config = ConfigDict(extra="allow")

    inspection: InspectionInfo = Field(
        default_factory=InspectionInfo
    )

    analysis_status: Literal["completed"]

    image_name: str
    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)

    overall_status: SafetyStatus

    safety_analysis: List[Finding]

    review_alerts: List[Alert]

    inspection_summary: InspectionSummary

    requires_manual_review: bool

    image_references: List[str] = Field(
        default_factory=list
    )

    notes: Optional[str] = None



class FindingNarrative(BaseModel):
    finding_id: str
    title: str
    observed_result: str
    interpretation: str
    recommendation: str
    confidence_note: Optional[str] = None
    requires_manual_review: bool = True


class ReportContent(BaseModel):
    report_title: str = "RASD Safety Inspection Report"
    executive_summary: str
    overall_status: Literal[
        "Review Required", "Potential Hazards Identified", "No Potential Obstruction Detected", "Insufficient Evidence"
    ]
    findings: List[FindingNarrative]
    alerts_and_limitations: List[str]
    conclusion: str
    inspector_review_required: bool = True


class GeneratedReport(BaseModel):
    inspection: InspectionInfo
    content: ReportContent
    source_data: Dict[str, Any] = Field(default_factory=dict)
    model: str
    generated_at: str
