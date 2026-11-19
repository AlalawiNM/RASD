CREATE TABLE IF NOT EXISTS inspectors (
    inspector_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email_address TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    account_status TEXT NOT NULL DEFAULT 'ACTIVE'
        CHECK (account_status IN ('ACTIVE', 'INACTIVE'))
);
CREATE TABLE IF NOT EXISTS buildings (
    building_id INTEGER PRIMARY KEY AUTOINCREMENT,
    building_name TEXT NOT NULL,
    building_type TEXT NOT NULL,
    building_location TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS zones (
    zone_id INTEGER PRIMARY KEY AUTOINCREMENT,
    building_id INTEGER NOT NULL,
    zone_name TEXT NOT NULL,
    floor_number INTEGER NOT NULL,
UNIQUE (zone_id, building_id),
    FOREIGN KEY (building_id)
        REFERENCES buildings(building_id)
        ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS inspections (
    inspection_id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspector_id INTEGER NOT NULL,
    building_id INTEGER NOT NULL,
    zone_id INTEGER NOT NULL,
    inspection_date TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    inspection_status TEXT NOT NULL DEFAULT 'PENDING',

    FOREIGN KEY (inspector_id)
        REFERENCES inspectors(inspector_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (building_id)
        REFERENCES buildings(building_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (zone_id)
        REFERENCES zones(zone_id)
        ON DELETE RESTRICT
            FOREIGN KEY (zone_id, building_id)
        REFERENCES zones(zone_id, building_id)
        ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS inspection_images (
    image_id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id INTEGER NOT NULL,
    image_path TEXT NOT NULL,
    upload_datetime TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (inspection_id)
        REFERENCES inspections(inspection_id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS ai_detections (
    detection_id INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id INTEGER NOT NULL,
    detected_class TEXT NOT NULL,
    confidence_score REAL NOT NULL
        CHECK (confidence_score BETWEEN 0 AND 1),
    bbox_x REAL NOT NULL,
    bbox_y REAL NOT NULL,
    bbox_width REAL NOT NULL,
    bbox_height REAL NOT NULL,

    FOREIGN KEY (image_id)
        REFERENCES inspection_images(image_id)
        ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS inspection_reports (
    report_id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspection_id INTEGER NOT NULL,
    report_generated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    report_file_path TEXT,

    FOREIGN KEY (inspection_id)
        REFERENCES inspections(inspection_id)
        ON DELETE RESTRICT
);