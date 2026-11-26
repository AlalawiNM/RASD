CREATE DATABASE building_safety_database;
USE building_safety_database;

CREATE TABLE Inspector (
    inspector_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    phone_number VARCHAR(20),
    password_hash VARCHAR(255) NOT NULL,
    account_status VARCHAR(20) DEFAULT 'Active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE Verification (
    verification_id INT AUTO_INCREMENT PRIMARY KEY,
    inspector_id INT NOT NULL,
    verification_code_hash VARCHAR(255) NOT NULL,
    expiration_time DATETIME NOT NULL,
    is_used BOOLEAN DEFAULT FALSE,

    FOREIGN KEY (inspector_id)
    REFERENCES Inspector(inspector_id)
);


CREATE TABLE Building (
    building_id INT AUTO_INCREMENT PRIMARY KEY,
    building_name VARCHAR(150) NOT NULL,
    building_address VARCHAR(255),
    building_type VARCHAR(100),
    number_of_floors INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE Zone (
    zone_id INT AUTO_INCREMENT PRIMARY KEY,
    building_id INT NOT NULL,
    zone_name VARCHAR(150) NOT NULL,
    floor_number INT,
    zone_description TEXT,

    FOREIGN KEY (building_id)
    REFERENCES Building(building_id)
);


CREATE TABLE Inspection (
    inspection_id INT AUTO_INCREMENT PRIMARY KEY,
    inspector_id INT NOT NULL,
    building_id INT NOT NULL,
    inspection_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    inspection_status VARCHAR(50) DEFAULT 'Pending',

    FOREIGN KEY (inspector_id)
    REFERENCES Inspector(inspector_id),

    FOREIGN KEY (building_id)
    REFERENCES Building(building_id)
);


CREATE TABLE Images (
    image_id INT AUTO_INCREMENT PRIMARY KEY,
    inspection_id INT NOT NULL,
    zone_id INT NOT NULL,
    image_path VARCHAR(500) NOT NULL,
    upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (inspection_id)
    REFERENCES Inspection(inspection_id),

    FOREIGN KEY (zone_id)
    REFERENCES Zone(zone_id)
);


CREATE TABLE AI_Analysis (
    analysis_id INT AUTO_INCREMENT PRIMARY KEY,
    image_id INT NOT NULL,
    detected_issue TEXT,
    safety_status VARCHAR(50),
    confidence_score DECIMAL(5,2),
    analysis_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (image_id)
    REFERENCES Images(image_id)
);


CREATE TABLE Safety_Violations (
    violation_id INT AUTO_INCREMENT PRIMARY KEY,
    inspection_id INT NOT NULL,
    zone_id INT NOT NULL,
    violation_type VARCHAR(150),
    description TEXT,
    severity VARCHAR(50),
    violation_status VARCHAR(50) DEFAULT 'Open',

    FOREIGN KEY (inspection_id)
    REFERENCES Inspection(inspection_id),

    FOREIGN KEY (zone_id)
    REFERENCES Zone(zone_id)
);


CREATE TABLE Inspection_Reports (
    report_id INT AUTO_INCREMENT PRIMARY KEY,
    inspection_id INT NOT NULL UNIQUE,
    report_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total_issues INT DEFAULT 0,
    overall_safety_status VARCHAR(50),
    report_file VARCHAR(500),

    FOREIGN KEY (inspection_id)
    REFERENCES Inspection(inspection_id)
);

SHOW TABLES;
