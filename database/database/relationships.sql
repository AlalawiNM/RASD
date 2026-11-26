
-- Building Safety Database Relationships

-- 1. Inspector to Verification
-- One Inspector can have many Verification records.

-- 2. Building to Zone
-- One Building can contain many Zones.

-- 3. Inspector to Inspection
-- One Inspector can perform many Inspections.

-- 4. Building to Inspection
-- One Building can have many Inspections.

-- 5. Inspection to Images
-- One Inspection can contain many Images.

-- 6. Zone to Images
-- One Zone can contain many Images.

-- 7. Images to AI Analysis
-- One Image can have an AI Analysis record.

-- 8. Inspection to Safety Violations
-- One Inspection can have many Safety Violations.

-- 9. Zone to Safety Violations
-- One Zone can have many Safety Violations.

-- 10. Inspection to Inspection Reports
-- Each Inspection can have one Report.
