# RASD - Smart Safety Inspection

RASD is our graduation project for AI-assisted building safety inspections. It helps inspectors review photos of safety equipment and identify possible access problems in hospitals and educational buildings.

## How it works

1. The inspector selects a building and zone, then uploads one or more images.
2. YOLO11s detects safety objects: fire extinguishers, fire hoses, emergency exits and exit signs.
3. YOLO-World detects possible obstacles, and spatial analysis checks their relationship to the safety objects.
4. The system saves the inspection and displays the detected objects, findings and review alerts.
5. Gemini uses the saved results to write a report. The inspector can view it online or download a PDF.

The inspection history keeps previous inspections and reports available. RASD provides a preliminary visual assessment; it does not replace an on-site safety inspection.

## Project structure

| Folder or file | Purpose |
|---|---|
| `ai/` | Object detection, spatial analysis and report generation |
| `ai/weights/best.pt` | Trained YOLO11s safety-object model |
| `ai/config/` | Model and training settings |
| `ai/notebooks/` | AI development notebooks |
| `ai/test_sample/` | Sample inspection images |
| `backend/` | FastAPI, database integration and PDF generation |
| `frontend/` | HTML, CSS and JavaScript interface |
| `database/` | MySQL schema and sample data |
| `tests/` | Automated tests for the integrated system |
| `docs/` | Project documentation |
| `requirements.txt` | Python dependencies |
| `.env.example` | Environment variable example |

## Requirements

- Python 3.10 or newer
- MySQL Server 8 and MySQL Workbench
- A Gemini API key from Google AI Studio

## Model files

| File | Location | Source |
|---|---|---|
| `best.pt` | `ai/weights/best.pt` | [ai/weights/best.pt](https://github.com/AlalawiNM/RASD/blob/main/ai/weights/best.pt) |
| `yolov8m-worldv2.pt` | Project root | [Ultralytics model](https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8m-worldv2.pt) |
| `ViT-B-32.pt` | `weights/clip/` | Downloaded automatically when needed by YOLO-World |

## Setup (Windows PowerShell)

1. Download the project:

   ```powershell
   git clone https://github.com/AlalawiNM/RASD.git
   cd RASD
   ```

2. Create the virtual environment and install the dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   playwright install chromium
   ```

3. Download `yolov8m-worldv2.pt` from the link above and place it in the project root.

4. In MySQL Workbench, run `database/schema.sql` and then `database/seed.sql` to create and populate the database. Use a fresh database for setup; back up existing data before running database scripts.

5. Create the environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

   Open `.env` and enter your Gemini API key after `GEMINI_API_KEY=`. Do not commit this file.

## Run the system

```powershell
python -m backend.main
```

Enter the MySQL password when prompted. Open http://127.0.0.1:8000 in your browser.

## Run the tests

From the project root, with the dependencies and Chromium installed:

```powershell
python -m pytest tests -q
```

The integrated test suite covers uploads, AI result handling, database integration, saved inspections, report generation, PDF export and browser interactions. The automated tests use mocked services and test data. The older AI-only tests under `ai/tests/` are retained separately; they are not part of this integrated test command.

## Team

| Workstream | Responsibility | Members |
|---|---|---|
| WS1 - System Design & Platform Development | Architecture, UI, database and web platform | Marah, Joure |
| WS2 - Computer Vision & AI | Object detection, hazard identification and model evaluation | Haneen, Mawadh |
| WS3 - System Integration | Connecting the AI, platform and database; integration testing and demo | Noura |
