# RASD – Smart Safety Inspection

RASD is a web platform that checks building safety from photos. An inspector
uploads one or more images of a zone, and the system:

1. detects safety objects (fire extinguisher, fire hose, emergency exit, exit sign) with a YOLO11s model,
2. detects possible obstacles (boxes, chairs, carts, ...) with YOLO-World,
3. checks if an obstacle overlaps the access area in front of each safety object,
4. saves the results in a MySQL database,
5. writes an inspection report with Gemini and exports it as a PDF.

The result is a **preliminary visual assessment**. It does not replace an on-site inspection.

## Project structure

```
RASD/
├── ai/                     AI pipeline (models, spatial analysis, Gemini report)
│   ├── weights/best.pt     YOLO11s safety-object model
│   └── report_generation/  Gemini report writing
├── backend/                FastAPI server, database access, PDF reports
├── frontend/               Web pages (HTML, CSS, JavaScript)
├── database/               MySQL schema and sample data
├── tests/                  Automated tests (pytest + Playwright)
├── docs/                   Integration specification
├── weights/clip/           CLIP weights for YOLO-World (downloaded automatically)
├── yolov8m-worldv2.pt      YOLO-World obstacle model (not in git)
├── requirements.txt
└── .env.example
```

## Requirements

- Python 3.10 or newer
- MySQL Server 8 and MySQL Workbench
- A Gemini API key (from Google AI Studio)

## Model weights

`best.pt` is included in the repository. The other two files are large, so download them and put them here:

| File | Where | How to get it |
|------|-------|---------------|
| `best.pt` | `ai/weights/best.pt` | Trained by the AI team (WS2). Already included in this repository |
| `yolov8m-worldv2.pt` | project root | Official Ultralytics model: https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8m-worldv2.pt |
| `ViT-B-32.pt` | `weights/clip/` | Downloaded automatically the first time YOLO-World runs |

## Setup (Windows PowerShell)

**1. Download the project**

```powershell
git clone https://github.com/AlalawiNM/RASD-WS3.git
cd RASD-WS3
```

**2. Create a virtual environment and install the packages**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
```

**3. Download `yolov8m-worldv2.pt`** (link in the table above) and put it in the project folder.

**4. Create the database**

In MySQL Workbench, open and run these files in order:

1. `database/schema.sql` (creates `building_safety_database` and its tables)
2. `database/seed.sql` (sample inspector, building and zones)

**5. Add the Gemini key**

```powershell
copy .env.example .env
```

Open `.env` and write your key after `GEMINI_API_KEY=`. Never upload `.env`.

## Run the system

From the project folder:

```powershell
python -m backend.main
```

Enter your MySQL password when asked, then open **http://127.0.0.1:8000** in the browser.

## Run the tests

The browser tests need the server, so use two terminals:

```powershell
# Terminal 1
python -m backend.main

# Terminal 2
python -m pytest -v
```

The tests use mock data for MySQL and Gemini, so they do not change your database.

## Team

| Workstream | Responsibility | Members |
|------------|----------------|---------|
| WS1 – System Design & Platform Development | Architecture, UI, database and the web platform | Marah, Joure |
| WS2 – Computer Vision & AI | Object detection, hazard identification and model evaluation | Haneen, Mawadh |
| WS3 – System Integration | Connecting the platform, AI and database; testing; demo | Noura |
