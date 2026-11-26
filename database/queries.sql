
USE building_safety_database;

-- 1. Display all inspectors
SELECT * FROM Inspector;

-- 2. Display all buildings
SELECT * FROM Building;

-- 3. Display all zones
SELECT * FROM Zone;

-- 4. Display all inspections
SELECT * FROM Inspection;

-- 5. Display inspection details
SELECT
    Inspection.inspection_id,
    Inspector.full_name,
    Building.building_name,
    Inspection.inspection_date,
    Inspection.inspection_status
FROM Inspection
JOIN Inspector
    ON Inspection.inspector_id = Inspector.inspector_id
JOIN Building
    ON Inspection.building_id = Building.building_id;

-- 6. Display uploaded images
SELECT
    Images.image_id,
    Images.image_path,
    Zone.zone_name,
    Inspection.inspection_id
FROM Images
JOIN Zone
    ON Images.zone_id = Zone.zone_id
JOIN Inspection
    ON Images.inspection_id = Inspection.inspection_id;

-- 7. Display AI analysis results
SELECT
    AI_Analysis.analysis_id,
    Images.image_path,
    AI_Analysis.detected_issue,
    AI_Analysis.safety_status,
    AI_Analysis.confidence_score
FROM AI_Analysis
JOIN Images
    ON AI_Analysis.image_id = Images.image_id;

-- 8. Display safety violations
SELECT
    safety_violations.violation_id,
    Zone.zone_name,
    safety_violations.violation_type,
    safety_violations.description,
    safety_violations.severity,
    safety_violations.violation_status
FROM safety_violations
JOIN Zone
    ON safety_violations.zone_id = Zone.zone_id;

-- 9. Display inspection reports
SELECT
    Inspection_Reports.report_id,
    Inspection_Reports.inspection_id,
    Inspection_Reports.total_issues,
    Inspection_Reports.overall_safety_status,
    Inspection_Reports.report_file
FROM Inspection_Reports;
