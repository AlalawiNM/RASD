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


class Finding(BaseModel):
    model_config = ConfigDict(extra="allow")
    class_name: str = Field(description="Detected safety class or finding type")
    status: Optional[str] = None
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    obstruction_status: Optional[str] = None
    count: Optional[int] = Field(default=None, ge=0)
    location_in_image: Optional[str] = None
    evidence_image: Optional[str] = None
    notes: Optional[str] = None


class Alert(BaseModel):
    model_config = ConfigDict(extra="allow")
    code: str
    message: Optional[str] = None
    severity: Optional[str] = None


class InspectionInput(BaseModel):
    """Normalized input accepted by generate_inspection_report()."""
    model_config = ConfigDict(extra="allow")
    inspection: InspectionInfo = Field(default_factory=InspectionInfo)
    findings: List[Finding] = Field(default_factory=list)
    alerts: List[Alert] = Field(default_factory=list)
    analysis_summary: Dict[str, Any] = Field(default_factory=dict)
    image_references: List[str] = Field(default_factory=list)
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
