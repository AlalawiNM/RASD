# Building Safety Database

## Project Description
The Building Safety Inspection System database is designed to manage building inspections, store inspection images, record AI analysis results, track safety violations, and generate inspection reports.

## Database Management System
- MySQL
- phpMyAdmin

## Database Name
`building_safety_database`

## Database Tables
The database contains nine tables:

1. Inspector
2. Verification
3. Building
4. Zone
5. Inspection
6. Images
7. AI_Analysis
8. safety_violations
9. Inspection_Reports

## Database Files

- `schema.sql`: Creates the database and its tables.
- `seed.sql`: Inserts sample data into the database.
- `queries.sql`: Contains SQL queries for retrieving and displaying data.

## Setup Instructions

1. Install MySQL and phpMyAdmin.
2. Open phpMyAdmin.
3. Execute `schema.sql` to create the database and tables.
4. Execute `seed.sql` to insert sample data into the empty database.
5. Execute `queries.sql` to retrieve and display database information.

## Notes
The sample data is for testing purposes only. The AI analysis results and image paths are demonstration data.
