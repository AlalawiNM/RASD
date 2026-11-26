
USE building_safety_database;

-- 1. Inspector
INSERT INTO Inspector
(full_name, email, phone_number, password_hash)
VALUES
('Test Inspector', 'inspector@test.com', '0500000000', 'DEMO_HASH');

-- 2. Verification
INSERT INTO Verification
(inspector_id, verification_code_hash, expiration_time)
VALUES
(1, 'DEMO_CODE_HASH', DATE_ADD(NOW(), INTERVAL 10 MINUTE));

-- 3. Building
INSERT INTO Building
(building_name, building_address, building_type, number_of_floors)
VALUES
('Main Office Building', 'Jeddah, Saudi Arabia', 'Office', 5);

-- 4. Zone
INSERT INTO Zone
(building_id, zone_name, floor_number, zone_description)
VALUES
(1, 'Emergency Exit Area', 1, 'Emergency exit zone'),
(1, 'Main Hall', 1, 'Main building hall'),
(1, 'Electrical Room', 2, 'Electrical safety area');

-- 5. Inspection
INSERT INTO Inspection
(inspector_id, building_id, inspection_status)
VALUES
(1, 1, 'Completed');

-- 6. Images
INSERT INTO Images
(inspection_id, zone_id, image_path)
VALUES
(1, 1, 'uploads/demo/emergency_exit.jpg'),
(1, 2, 'uploads/demo/main_hall.jpg'),
(1, 3, 'uploads/demo/electrical_room.jpg');

-- 7. AI Analysis
INSERT INTO AI_Analysis
(image_id, detected_issue, safety_status, confidence_score)
VALUES
(1, 'Emergency exit inspection', 'Needs Review', 92.50),
(2, 'No visible safety issue', 'Safe', 98.00),
(3, 'Electrical area inspection', 'Needs Review', 87.50);

-- 8. Safety Violations
INSERT INTO safety_violations
(inspection_id, zone_id, violation_type, description, severity)
VALUES
(1, 1, 'Emergency Exit', 'Demo safety observation', 'Medium');

-- 9. Inspection Reports
INSERT INTO Inspection_Reports
(inspection_id, total_issues, overall_safety_status, report_file)
VALUES
(1, 1, 'Needs Review', 'reports/demo_report.pdf');

