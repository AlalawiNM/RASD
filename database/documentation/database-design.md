
# Database Design Documentation

## 1. Project Overview
The Building Safety Inspection System database manages building information, inspectors, inspections, uploaded images, AI analysis results, safety violations, and inspection reports.

## 2. Database Information
- Database Name: building_safety_database
- DBMS: MySQL
- Interface: phpMyAdmin

## 3. Database Tables

### 1. Inspector
Stores inspector account information.
Primary Key: inspector_id

### 2. Verification
Stores verification codes associated with inspectors.
Primary Key: verification_id
Foreign Key: inspector_id

### 3. Building
Stores building information such as name, address, type, and number of floors.
Primary Key: building_id

### 4. Zone
Stores areas or zones inside each building.
Primary Key: zone_id
Foreign Keys: building_id

### 5. Inspection
Stores inspection records and their status.
Primary Key: inspection_id
Foreign Keys: inspector_id, building_id

### 6. Images
Stores uploaded inspection image paths.
Primary Key: image_id
Foreign Keys: inspection_id, zone_id

### 7. AI_Analysis
Stores AI analysis results for uploaded images.
Primary Key: analysis_id
Foreign Key: image_id

### 8. safety_violations
Stores detected safety violations.
Primary Key: violation_id
Foreign Keys: inspection_id, zone_id

### 9. Inspection_Reports
Stores generated inspection reports.
Primary Key: report_id
Foreign Key: inspection_id

## 4. Database Relationships
- Inspector has many Verification records.
- Building has many Zones.
- Inspector can perform many Inspections.
- Building can have many Inspections.
- Inspection can contain many Images.
- Zone can contain many Images.
- Images can have AI Analysis records.
- Inspection can have many Safety Violations.
- Zone can have many Safety Violations.
- Each Inspection can have one Report.

## 5. Database Files
- schema.sql: Creates the database tables.
- seed.sql: Inserts sample data.
- queries.sql: Contains database retrieval queries.
- relationships.sql: Documents database relationships.

## 6. Notes
Sample records are provided for testing purposes only.
Image paths and report paths are demonstration values.
