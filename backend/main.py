from pathlib import Path

# Read GEMINI_API_KEY and GEMINI_MODEL from the .env file (if it exists).
# This must run before the Gemini code is imported.
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

from contextlib import contextmanager
from getpass import getpass
from fastapi import UploadFile, File, Form
from uuid import uuid4
from fastapi import FastAPI, HTTPException
from backend import pdf_generator
from backend.pdf_generator import (
    generate_report_pdf, generate_batch_pdf,
    save_report_json, load_report_json
)
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles
import mysql.connector
import uvicorn
import json
import re
from backend.inspection_repository import save_inspection, save_inspection_batch
from backend.images import (
    prepare_image, ImageUploadError, MAX_BATCH_IMAGES,
    MAX_BATCH_BYTES, MAX_BATCH_PIXELS,
    read_saved_images, read_saved_rows
)
from fastapi.responses import FileResponse, Response
from ai.report_generation import (
    generate_inspection_report as generate_gemini_report
)
import logging

from ai.inspection_pipeline import (
    run_inspection,
    OUTPUT_DIR as INSPECTION_OUTPUT_DIR
)

logger = logging.getLogger(__name__)
app = FastAPI(title="RASD Platform API")


# Connect to the existing MySQL database

def get_connection():

    try:

        return mysql.connector.connect(
            host="localhost",
            port=3306,
            user="root",
            password=app.state.db_password,
            database="building_safety_database"
        )

    except mysql.connector.Error as error:

        logger.error(
            "Database connection failed. Error code: %s",
            error.errno
        )

        raise HTTPException(
            status_code=503,
            detail="Database connection unavailable. Please try again later."
        ) from None


# Open a connection for one request and close it automatically
@contextmanager
def db_connection():
    """Open a database connection and always close it when the block ends."""
    connection = get_connection()
    try:
        yield connection
    finally:
        connection.close()



# ============================================================
# Buildings and zones
# ============================================================

# GET all buildings (used by the dashboard and the analysis form)
@app.get("/api/buildings")
def get_buildings():

    with db_connection() as connection:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT b.building_id,
                   b.building_name,
                   b.building_type,
                   b.building_address,
                   COUNT(z.zone_id) AS zone_count
            FROM Building b
            LEFT JOIN Zone z
               ON b.building_id = z.building_id
            GROUP BY b.building_id,
                     b.building_name,
                     b.building_type,
                     b.building_address
            ORDER BY b.building_id
        """)

        return cursor.fetchall()


# GET the zones of one building
@app.get("/api/buildings/{building_id}/zones")
def get_zones(building_id: int):

    with db_connection() as connection:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT zone_id,
                   zone_name,
                   floor_number
            FROM Zone
            WHERE building_id = %s
        """, (building_id,))

        return cursor.fetchall()

# Building request model
class BuildingCreate(BaseModel):
    building_name: str = Field(min_length=1, max_length=150)
    building_type: str = Field(min_length=1, max_length=100)
    building_address: str = Field(min_length=1, max_length=255)


# Zone request model
class ZoneCreate(BaseModel):
    zone_name: str = Field(min_length=1, max_length=150)
    floor_number: int


# POST a new building
@app.post("/api/buildings", status_code=201)
def create_building(building: BuildingCreate):

    if not all([
        building.building_name.strip(),
        building.building_type.strip(),
        building.building_address.strip()
    ]):
        raise HTTPException(
            status_code=400,
            detail="Building fields cannot be empty"
        )

    with db_connection() as connection:
        try:
            cursor = connection.cursor()

            cursor.execute("""
            INSERT INTO Building (
                building_name,
                building_type,
                building_address
            )
            VALUES (%s, %s, %s)
        """, (
                building.building_name.strip(),
                building.building_type.strip(),
                building.building_address.strip()
            ))

            building_id = cursor.lastrowid
            connection.commit()

            return {
                "message": "Building registered successfully",
                "building_id": building_id
            }

        except mysql.connector.Error:
            connection.rollback()
            raise HTTPException(
                status_code=500,
                detail="Failed to register building"
            )


# POST a new zone inside a building
@app.post("/api/buildings/{building_id}/zones", status_code=201)
def create_zone(building_id: int, zone: ZoneCreate):

    if not zone.zone_name.strip():
        raise HTTPException(
            status_code=400,
            detail="Zone name cannot be empty"
        )

    with db_connection() as connection:
        try:
            cursor = connection.cursor()

            cursor.execute("""
            SELECT building_id
            FROM Building
            WHERE building_id = %s
        """, (building_id,))

            if cursor.fetchone() is None:
                raise HTTPException(
                    status_code=404,
                    detail="Building not found"
                )

            cursor.execute("""
            INSERT INTO Zone (
                building_id,
                zone_name,
                floor_number
            )
            VALUES (%s, %s, %s)
        """, (
                building_id,
                zone.zone_name.strip(),
                zone.floor_number
            ))

            zone_id = cursor.lastrowid
            connection.commit()

            return {
                "message": "Zone registered successfully",
                "zone_id": zone_id
            }

        except mysql.connector.Error:
            connection.rollback()
            raise HTTPException(
                status_code=500,
                detail="Failed to register zone"
            )

# Directory for uploaded inspection images
UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


# ============================================================
# Upload and AI analysis
# ============================================================

# Make sure the zone exists and belongs to the chosen building
def _validate_inspection_zone(building_id, zone_id):
    with db_connection() as connection:
        cursor = connection.cursor()
        try:
            cursor.execute("""
                SELECT zone_id FROM Zone
                WHERE zone_id = %s AND building_id = %s
            """, (zone_id, building_id))
            if cursor.fetchone() is None:
                raise HTTPException(status_code=400, detail="Invalid building or zone")
        finally:
            cursor.close()


# Check one uploaded image (size, format, rotation)
def _prepare_upload(upload):
    try:
        return prepare_image(upload.file)
    except ImageUploadError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from None


# Delete saved files if the database save failed
def _cleanup_uncommitted_images(paths):
    for path in paths:
        for target in (path, INSPECTION_OUTPUT_DIR / f"{path.stem}_inspection.jpg",
                       INSPECTION_OUTPUT_DIR / f"{path.stem}_inspection.json"):
            try:
                target.unlink(missing_ok=True)
            except OSError:
                logger.warning("Unable to clean an uncommitted inspection file")


# Save the image to disk and run the AI pipeline on it
def _analyze_prepared(upload, prepared, paths):
    filename = uuid4().hex + prepared.extension
    path = UPLOAD_DIR / filename
    paths.append(path)
    try:
        path.write_bytes(prepared.content)
        analysis = run_inspection(path)
        if (analysis.get("analysis_status") != "completed"
                or analysis["image_width"] != prepared.width
                or analysis["image_height"] != prepared.height
                or analysis.get("image_name", filename) != filename):
            raise ValueError("Analysis does not match the stored image")
    except Exception:
        logger.exception("AI inspection failed")
        raise HTTPException(status_code=500, detail="AI image analysis failed") from None
    return {
        "original_filename": upload.filename,
        "stored_filename": filename,
        "original_image_width": prepared.source_width,
        "original_image_height": prepared.source_height,
        "image_width": analysis["image_width"],
        "image_height": analysis["image_height"],
        "analysis_status": "completed",
        "annotated_image_url": "/inspection-images/" + analysis["annotated_filename"],
        "analysis_results": analysis,
    }


# POST one image -> AI analysis -> save to database
@app.post("/api/upload", status_code=201)
def upload_image(
    building_id: int = Form(...),
    zone_id: int = Form(...),
    image: UploadFile = File(...)
):
    _validate_inspection_zone(building_id, zone_id)
    prepared = _prepare_upload(image)
    paths = []
    try:
        item = _analyze_prepared(image, prepared, paths)
    except Exception:
        _cleanup_uncommitted_images(paths)
        raise
    try:
        with db_connection() as connection:
            database_result = save_inspection(
                connection=connection, building_id=building_id, zone_id=zone_id,
                filename=item["stored_filename"], analysis_results=item["analysis_results"]
            )
    except Exception:
        # Preserve evidence if the database commit outcome is uncertain.
        logger.exception("Failed to save inspection results")
        raise HTTPException(status_code=500, detail="Failed to save inspection results") from None
    return {"upload_status": "success", **database_result,
            "building_id": building_id, "zone_id": zone_id, **item}


# POST several images (same zone) -> one inspection
@app.post("/api/upload/batch", status_code=201)
def upload_images_batch(
    building_id: int = Form(...),
    zone_id: int = Form(...),
    images: list[UploadFile] = File(...)
):
    """Analyze images sequentially and save them in a single DB transaction.

    Stage 2 API only: not yet connected to the history/report interface.
    Reject the entire batch if a file is invalid or any analysis fails.
    """
    if not 1 <= len(images) <= MAX_BATCH_IMAGES:
        raise HTTPException(status_code=400, detail=f"Select 1 to {MAX_BATCH_IMAGES} images")
    _validate_inspection_zone(building_id, zone_id)
    prepared_images = []
    input_bytes = stored_bytes = pixels = 0
    for index, upload in enumerate(images, 1):
        try:
            prepared = _prepare_upload(upload)
        except HTTPException as error:
            raise HTTPException(status_code=error.status_code,
                                detail=f"Image {index}: {error.detail}") from None
        input_bytes += prepared.input_bytes
        stored_bytes += len(prepared.content)
        pixels += prepared.width * prepared.height
        if max(input_bytes, stored_bytes) > MAX_BATCH_BYTES or pixels > MAX_BATCH_PIXELS:
            raise HTTPException(status_code=413, detail="Batch exceeds 80 MB or 80 megapixels")
        prepared_images.append(prepared)
    paths = []
    items = []
    try:
        for index, (upload, prepared) in enumerate(zip(images, prepared_images), 1):
            try:
                items.append(_analyze_prepared(upload, prepared, paths))
            except HTTPException as error:
                raise HTTPException(status_code=error.status_code,
                                    detail=f"Image {index}: {error.detail}. No inspection was saved.") from None
    except Exception:
        _cleanup_uncommitted_images(paths)
        raise
    try:
        with db_connection() as connection:
            saved = save_inspection_batch(connection, building_id, zone_id, [
                {"filename": item["stored_filename"], "analysis_results": item["analysis_results"]}
                for item in items
            ])
    except Exception:
        # A lost commit acknowledgement can leave valid DB rows; do not delete evidence blindly.
        logger.exception("Failed to save inspection batch")
        raise HTTPException(status_code=500, detail="Failed to save inspection results") from None
    return {"upload_status": "success", "database_status": saved["database_status"],
            "inspection_id": saved["inspection_id"], "inspector_id": saved["inspector_id"],
            "building_id": building_id, "zone_id": zone_id, "image_count": len(items),
            "analysis_status": "completed", "images": [
                {**item, **db_item} for item, db_item in zip(items, saved["images"])
            ]}


# Serve the existing frontend
PROJECT_DIR = Path(__file__).resolve().parent.parent

# ============================================================
# Single-image report
# ============================================================

# Read one inspection + its analysis + its report (used by many routes)
def load_inspection_report(
    inspection_id,
    generate=False,
    *,
    require_report=True
):

    with db_connection() as connection:
        cursor = connection.cursor(dictionary=True)
        try:

            cursor.execute("""
            SELECT
                i.inspection_id,
                i.inspection_date,
                i.inspection_status,
                ins.full_name AS inspector_name,
                b.building_id,
                b.building_name,
                b.building_type,
                b.building_address,
                z.zone_id,
                z.zone_name,
                z.floor_number,
                img.image_id,
                img.image_path,
                ai.analysis_id,
                ai.safety_status,
                ai.detected_issue

            FROM Inspection i

            JOIN Inspector ins
                ON i.inspector_id = ins.inspector_id

            JOIN Building b
                ON i.building_id = b.building_id

            JOIN Images img
                ON i.inspection_id = img.inspection_id

            JOIN Zone z
                ON img.zone_id = z.zone_id
                AND z.building_id = i.building_id

            JOIN AI_Analysis ai
                ON img.image_id = ai.image_id

            WHERE i.inspection_id = %s
        """, (inspection_id,))

            records = cursor.fetchall()

            if not records:
                raise HTTPException(
                    status_code=404,
                    detail="Inspection results not found"
                )

            # Current MVP supports one analyzed image per inspection
            if len(records) != 1:
                raise HTTPException(
                    status_code=409,
                    detail="This report requires one analyzed image"
                )

            record = records[0]

            filename = Path(record["image_path"]).name

            # Validate the generated image filename
            if not re.fullmatch(
                r"[0-9a-f]{32}\.(jpg|png)",
                filename
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Detailed results are unavailable for this inspection"
                )

            image_stem = Path(filename).stem

            json_path = (
                INSPECTION_OUTPUT_DIR /
                f"{image_stem}_inspection.json"
            )

            annotated_filename = (
                f"{image_stem}_inspection.jpg"
            )

            annotated_path = (
                INSPECTION_OUTPUT_DIR / annotated_filename
            )

            if not json_path.is_file() or not annotated_path.is_file():
                raise HTTPException(
                    status_code=404,
                    detail="Inspection output files not found"
                )

            with json_path.open("r", encoding="utf-8") as file:
                analysis_results = json.load(file)

            # Verify consistency between saved results and MySQL
            if (
                analysis_results["image_name"] != filename
                or analysis_results["overall_status"]
                != record["safety_status"]
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Saved inspection results are inconsistent"
                )

            summary = analysis_results["inspection_summary"]

            # Create the report only when explicitly requested
            if generate:

                cursor.execute("""
                INSERT INTO Inspection_Reports (
                    inspection_id,
                    total_issues,
                    overall_safety_status
                )
                VALUES (%s, %s, %s)

                ON DUPLICATE KEY UPDATE
                    report_id = report_id
            """, (
                    inspection_id,
                    summary["potentially_blocked"],
                    analysis_results["overall_status"]
                ))

            # Retrieve the report reference
            cursor.execute("""
            SELECT
                report_id,
                report_date,
                total_issues,
                overall_safety_status,
                report_file

            FROM Inspection_Reports

            WHERE inspection_id = %s
        """, (inspection_id,))

            report = cursor.fetchone()

            if report is None and (generate or require_report):
                raise HTTPException(
                    status_code=404,
                    detail="Report has not been generated"
                    )

            if generate:
                connection.commit()

            return {
                "report_status": "ready",
                "report": report,
                "inspection": record,
                "analysis_results": analysis_results,
                "annotated_image_url": (
                    "/inspection-images/" +
                    annotated_filename
                )
            }

        except HTTPException:

            connection.rollback()
            raise

        except Exception:

            connection.rollback()

            logger.exception("Report operation failed")

            raise HTTPException(
                status_code=500,
                detail="Failed to process inspection report"
            )
        finally:
            cursor.close()



# POST: create the Gemini report for a single-image inspection, then the PDF
@app.post("/api/inspections/{inspection_id}/report")
def generate_inspection_report(inspection_id: int):

    # Retrieve existing inspection and CV results
    report_data = load_inspection_report(
        inspection_id,
        generate=True
    )

    inspection = report_data["inspection"]

    # Preserve the original Computer Vision JSON
    gemini_input = dict(
        report_data["analysis_results"]
    )

    # Technical provenance is stored in the original analysis JSON; no need to send it to Gemini.
    gemini_input.pop("model_provenance", None)
    gemini_input.pop("contract_version", None)

    # Add inspection metadata from MySQL
    gemini_input["inspection"] = {
        "inspection_id": str(
            inspection["inspection_id"]
        ),
        "building_name": inspection["building_name"],
        "building_type": inspection["building_type"],
        "building_location": inspection["building_address"],
        "floor": (
            str(inspection["floor_number"])
            if inspection["floor_number"] is not None
            else None
        ),
        "zone": inspection["zone_name"],
        "inspection_date": (
            inspection["inspection_date"].isoformat()
            if inspection["inspection_date"]
            else None
        ),
        "inspector_name": inspection["inspector_name"]
    }

 
    # Check if the AI report already exists
    try:

        generated_report = load_report_json(
            inspection_id
        )

    except (OSError, ValueError):

        logger.exception("Failed to read saved report")

        raise HTTPException(
            status_code=500,
            detail="Failed to read saved AI report"
        )

    # Generate only if no saved report exists
    if generated_report is None:

        try:

            generated_report = generate_gemini_report(
                gemini_input
            )

        except Exception as error:

            logger.error(
                "Gemini report generation failed: %s",
                type(error).__name__
            )

            raise HTTPException(
                status_code=502,
                detail="AI report generation failed"
            )

        # Save generated report
        try:

            save_report_json(
                inspection_id,
                generated_report
            )

        except OSError:

            logger.exception("Failed to save AI report")

            raise HTTPException(
                status_code=500,
                detail="Failed to save AI report"
            )


    # Generate PDF from the saved AI report
    try:

        annotated_image_path = (
            INSPECTION_OUTPUT_DIR /
            f"{Path(inspection['image_path']).stem}_inspection.jpg"
        )

        pdf_path = generate_report_pdf(
            inspection_id,
            generated_report,
            annotated_image_path,
            original_image_path=UPLOAD_DIR / Path(inspection["image_path"]).name,
            analysis_results=report_data["analysis_results"]
        )

    except Exception:

        logger.exception("PDF generation failed")

        raise HTTPException(
            status_code=500,
            detail="Failed to generate PDF report"
        )

  
    # Save PDF path in MySQL
    relative_pdf_path = f"reports/{pdf_path.name}"

    with db_connection() as connection:
        try:
            cursor = connection.cursor()

            try:
                cursor.execute("""
                UPDATE Inspection_Reports
                SET report_file = %s
                WHERE inspection_id = %s
            """, (
                    relative_pdf_path,
                    inspection_id
                ))

                connection.commit()

            finally:
                cursor.close()

        except mysql.connector.Error:

            connection.rollback()

            logger.exception("Failed to save PDF path")

            raise HTTPException(
                status_code=500,
                detail="Failed to save PDF path"
            )

    report_data["report"]["report_file"] = relative_pdf_path
    report_data["generated_report"] = generated_report
    report_data["pdf_filename"] = pdf_path.name

    return report_data






# GET the saved single-image report
@app.get("/api/inspections/{inspection_id}/report")
def get_inspection_report(inspection_id: int):

    report_data = load_inspection_report(
        inspection_id,
        generate=False
    )

    try:

        report_data["generated_report"] = load_report_json(
            inspection_id
        )

    except (OSError, ValueError):

        logger.exception("Failed to read saved report")

        raise HTTPException(
            status_code=500,
            detail="Failed to read saved AI report"
        )

    return report_data

# GET the single-image PDF file
@app.get("/api/inspections/{inspection_id}/report/pdf")
def download_inspection_pdf(inspection_id: int):
    # Rebuild only the derived PDF from saved evidence and cached narrative.
    # Never rerun CV or call Gemini from this endpoint.
    pdf_path = _rebuild_saved_pdf(inspection_id)
    try:
        pdf_bytes = pdf_path.read_bytes()
    except OSError:
        logger.exception("Unable to read rebuilt PDF")
        raise HTTPException(status_code=500, detail="Unable to download PDF") from None
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="inspection_{inspection_id}_report.pdf"',
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


# GET the original (not annotated) image for the viewer
@app.get("/api/inspections/{inspection_id}/image")
def get_original_inspection_image(inspection_id: int):

    import cv2
    

    report_data = load_inspection_report(
        inspection_id,
        generate=False,
        require_report=False
    )

    inspection = report_data["inspection"]
    analysis = report_data["analysis_results"]

    filename = Path(inspection["image_path"]).name

    if not re.fullmatch(
        r"[0-9a-f]{32}\.(jpg|png)",
        filename
    ):
        raise HTTPException(
            status_code=409,
            detail="Invalid inspection image reference"
        )

    image_path = (UPLOAD_DIR / filename).resolve()

    if image_path.parent != UPLOAD_DIR.resolve():
        raise HTTPException(
            status_code=409,
            detail="Invalid inspection image path"
        )

    if not image_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Original inspection image not found"
        )

    image = cv2.imread(str(image_path))

    if image is None:
        raise HTTPException(
            status_code=422,
            detail="Unable to read inspection image"
        )

    height, width = image.shape[:2]

    if (
        width != analysis["image_width"]
        or height != analysis["image_height"]
    ):
        raise HTTPException(
            status_code=409,
            detail="Image dimensions do not match detection results"
        )

    success, encoded_image = cv2.imencode(".png", image)

    if not success:
        raise HTTPException(
            status_code=500,
            detail="Unable to prepare inspection image"
        )

    return Response(
        content=encoded_image.tobytes(),
        media_type="image/png",
        headers={
            "Cache-Control": "no-store"
        }
    )


# Rebuild the PDF from the saved report JSON (no Gemini call)
def _rebuild_saved_pdf(inspection_id: int):
    data = load_inspection_report(inspection_id, generate=False)
    try:
        cached = load_report_json(inspection_id)
        if cached is None:
            raise HTTPException(status_code=409, detail="Generate the inspection report first")
        pdf_path = generate_report_pdf(
            inspection_id, cached,
            INSPECTION_OUTPUT_DIR / f"{Path(data['inspection']['image_path']).stem}_inspection.jpg",
            original_image_path=UPLOAD_DIR / Path(data["inspection"]["image_path"]).name,
            analysis_results=data["analysis_results"]
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Saved PDF refresh failed")
        raise HTTPException(status_code=500, detail="Unable to refresh saved PDF") from None
    relative = f"reports/{pdf_path.name}"
    with db_connection() as connection:
        try:
            cursor = connection.cursor()
            try:
                cursor.execute("UPDATE Inspection_Reports SET report_file = %s WHERE inspection_id = %s", (relative, inspection_id))
                connection.commit()
            finally:
                cursor.close()
        except mysql.connector.Error:
            connection.rollback()
            raise HTTPException(status_code=500, detail="Unable to save PDF reference") from None
    return pdf_path


# ============================================================
# Inspection history
# ============================================================

# Which buttons the history page can show (report ready? PDF ready?)
def _history_availability(record, single_image=True):
    filename = Path(record.get("image_path") or "").name
    valid = single_image and bool(re.fullmatch(r"[0-9a-f]{32}\.(jpg|png)", filename))
    stem = Path(filename).stem
    analysis_available = bool(valid and record.get("analysis_id") is not None
        and (INSPECTION_OUTPUT_DIR / f"{stem}_inspection.json").is_file()
        and (INSPECTION_OUTPUT_DIR / f"{stem}_inspection.jpg").is_file())
    inspection_id = int(record["inspection_id"])
    reports_dir = Path(__file__).resolve().parent / "reports"
    report_json = reports_dir / f"inspection_{inspection_id}_report.json"
    pdf_filename = f"inspection_{inspection_id}_report.pdf"
    report_available = bool(analysis_available and record.get("report_id") is not None
                            and report_json.is_file())
    pdf_available = bool(report_available and record.get("report_file") == f"reports/{pdf_filename}"
                         and (reports_dir / pdf_filename).is_file())
    return {
        "analysis_available": analysis_available,
        "original_image_available": bool(analysis_available and (UPLOAD_DIR / filename).is_file()),
        "report_available": report_available,
        "pdf_available": pdf_available,
        "report_state": ("Ready" if pdf_available else "PDF pending" if report_available
                         else "Incomplete" if record.get("report_id") is not None else "Not generated"),
    }


# Read inspection rows for the history page, grouped by inspection id
def _history_rows(inspection_id=None):
    """Retrieve each inspection and all its images with a single joined query."""
    with db_connection() as connection:
        cursor = connection.cursor(dictionary=True)
        try:
            query = """
            SELECT i.inspection_id, i.inspection_date, i.inspection_status,
                   b.building_id, b.building_name, b.building_type,
                   b.building_address, ins.full_name AS inspector_name,
                   z.zone_id, z.zone_name, z.floor_number,
                   img.image_id, img.image_path, ai.analysis_id, ai.safety_status,
                   r.report_id, r.report_file
            FROM Inspection i
            JOIN Building b ON b.building_id = i.building_id
            JOIN Inspector ins ON ins.inspector_id = i.inspector_id
            LEFT JOIN Images img ON img.inspection_id = i.inspection_id
            LEFT JOIN Zone z ON z.zone_id = img.zone_id AND z.building_id = i.building_id
            LEFT JOIN AI_Analysis ai ON ai.image_id = img.image_id
            LEFT JOIN Inspection_Reports r ON r.inspection_id = i.inspection_id
        """
            order = " ORDER BY i.inspection_date DESC, i.inspection_id DESC, img.image_id, ai.analysis_id"
            if inspection_id is None:
                cursor.execute(query + order)
            else:
                cursor.execute(query + " WHERE i.inspection_id = %s" + order, (inspection_id,))
            groups = {}
            for row in cursor.fetchall():
                groups.setdefault(row["inspection_id"], []).append(row)
            return groups
        except mysql.connector.Error:
            logger.exception("Inspection history query failed")
            raise HTTPException(500, "Unable to load inspection history") from None
        finally:
            cursor.close()


# Build one history card (one per inspection, not per image)
def _history_entry(rows, evidence=None):
    """One history item per inspection, not per image."""
    row = rows[0]
    inspection_id = row["inspection_id"]
    image_count = len({r["image_id"] for r in rows if r.get("image_id") is not None})
    zone_ids = {r.get("zone_id") for r in rows}
    same_zone = len(zone_ids) == 1 and None not in zone_ids
    analysis_available = evidence is not None
    original_available = bool(evidence and all(i["original_image_available"] for i in evidence["images"]))
    report_available = False
    cached_available = False
    if analysis_available:
        try:
            cached = load_report_json(inspection_id)
            if image_count > 1:
                cached_available = (isinstance(cached, dict)
                    and cached.get("report_type") == "batch-v1"
                    and cached.get("source_digest") == evidence_digest(build_batch_input(evidence)))
            else:
                cached_available = (isinstance(cached, dict)
                    and isinstance(cached.get("content"), dict)
                    and cached.get("report_type") != "batch-v1")
        except (OSError, ValueError, KeyError, TypeError):
            cached_available = False
        report_available = bool(cached_available and row.get("report_id") is not None)
    pdf_filename = f"inspection_{inspection_id}_report.pdf"
    pdf_available = bool(report_available and row.get("report_file") == f"reports/{pdf_filename}"
                         and (pdf_generator.REPORTS_DIR / pdf_filename).is_file())
    return {
        "inspection_id": inspection_id, "inspection_date": row["inspection_date"],
        "inspection_status": row["inspection_status"], "building_id": row["building_id"],
        "building_name": row["building_name"], "building_type": row["building_type"],
        "zone_id": row["zone_id"] if same_zone else None,
        "zone_name": row["zone_name"] if same_zone else "Multiple / unavailable",
        "floor_number": row["floor_number"] if same_zone else None,
        "safety_status": evidence["overall_status"] if evidence else "Not assessed",
        "image_count": image_count, "report_id": row.get("report_id"),
        "analysis_available": analysis_available, "original_image_available": original_available,
        "report_available": report_available, "pdf_available": pdf_available,
        "report_state": ("Ready" if pdf_available else "PDF pending" if report_available
                         else "Incomplete" if cached_available or row.get("report_id") is not None
                         else "Not generated"),
    }


# GET the inspection history list
@app.get("/api/inspections")
def list_inspections():
    inspections = []
    for inspection_id, rows in _history_rows().items():
        try:
            evidence = read_saved_rows(rows, inspection_id, INSPECTION_OUTPUT_DIR, UPLOAD_DIR)
        except HTTPException:
            evidence = None
        inspections.append(_history_entry(rows, evidence))
    return {"inspections": inspections, "total": len(inspections)}


# GET one inspection with all its images for the history page
@app.get("/api/inspections/{inspection_id}/history-detail")
def get_history_detail(inspection_id: int):
    rows = _history_rows(inspection_id).get(inspection_id, [])
    evidence = read_saved_rows(rows, inspection_id, INSPECTION_OUTPUT_DIR, UPLOAD_DIR)
    return {**evidence, "history": _history_entry(rows, evidence)}


# GET a saved single-image analysis (no AI re-run)
@app.get("/api/inspections/{inspection_id}/analysis")
def get_saved_analysis(inspection_id: int):
    data = load_inspection_report(inspection_id, generate=False, require_report=False)
    record = dict(data["inspection"])
    record.update(data["report"] or {})
    availability = _history_availability(record)
    return {"inspection": data["inspection"], "analysis_results": data["analysis_results"],
            "annotated_image_url": data["annotated_image_url"], **availability}


# ============================================================
# Multi-image inspection
# ============================================================

# GET all images of a multi-image inspection
@app.get("/api/inspections/{inspection_id}/images")
def get_inspection_images(inspection_id: int):
    with db_connection() as connection:
        try:
            return read_saved_images(connection, inspection_id, INSPECTION_OUTPUT_DIR, UPLOAD_DIR)
        except mysql.connector.Error:
            logger.exception("Unable to retrieve inspection images")
            raise HTTPException(500, "Unable to retrieve inspection images") from None


# GET the original file of one image in a multi-image inspection
@app.get("/api/inspections/{inspection_id}/images/{image_id}/image")
def get_saved_original_image(inspection_id: int, image_id: int):
    import cv2

    data = get_inspection_images(inspection_id)
    item = next((image for image in data["images"] if image["image_id"] == image_id), None)
    if item is None:
        raise HTTPException(404, "Image does not belong to this inspection")
    path = (UPLOAD_DIR / item["stored_filename"]).resolve()
    if path.parent != UPLOAD_DIR.resolve() or not path.is_file():
        raise HTTPException(404, "Original inspection image not found")
    image = cv2.imread(str(path))
    if image is None:
        raise HTTPException(422, "Unable to read inspection image")
    analysis = item["analysis_results"]
    if image.shape[:2] != (analysis["image_height"], analysis["image_width"]):
        raise HTTPException(409, "Image dimensions do not match detection results")
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise HTTPException(500, "Unable to prepare inspection image")
    return Response(content=encoded.tobytes(), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


# Combined narrative API: PDF and report UI integration follow in the next stage.
from ai.report_generation.batch_report import build_batch_input, evidence_digest, generate_batch_report
from threading import Lock

_batch_report_lock = Lock()


# Load the combined report; if generate=True, call Gemini once and save it
def _batch_report_data(inspection_id, generate=False):
    data = get_inspection_images(inspection_id)
    if data["image_count"] < 2:
        raise HTTPException(409, "Use the single-image report endpoint")
    try:
        source = build_batch_input(data)
        digest = evidence_digest(source)
    except (ValueError, KeyError, TypeError):
        raise HTTPException(409, "Invalid saved batch evidence") from None
    with _batch_report_lock:
        try:
            cached = load_report_json(inspection_id)
        except (OSError, ValueError):
            raise HTTPException(500, "Unable to read saved report") from None
        if cached is not None:
            if (not isinstance(cached, dict) or cached.get("report_type") != "batch-v1"
                    or cached.get("source_digest") != digest):
                raise HTTPException(409, "Saved report does not match current evidence")
            return cached
        if not generate:
            raise HTTPException(404, "Combined report has not been generated")
        try:
            report = generate_batch_report(source)
        except Exception as error:
            # Local diagnostic: do not log API responses, keys, prompts, or image data.
            import os
            import traceback
            frames = traceback.extract_tb(error.__traceback__)
            location = " -> ".join(
                f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}"
                for frame in frames[-5:]
            )
            reason = "Details omitted for privacy"
            if isinstance(error, RuntimeError):
                reason = str(error)
                key = os.getenv("GEMINI_API_KEY", "")
                if key:
                    reason = reason.replace(key, "[REDACTED]")
                reason = re.sub(r"https?://[^\s]+", "[URL REDACTED]", reason)
                reason = re.sub(r"(?:AIza[\w-]+|AQ\.[\w-]+)", "[REDACTED]", reason)
                reason = " ".join(reason.split())[:500]
            code = getattr(error, "code", None)
            if not isinstance(code, int):
                code = None
            logger.error(
                "Batch Gemini diagnostic: %s | code=%s | reason=%s | location=%s",
                type(error).__name__, code, reason, location
            )
            raise HTTPException(502, "Combined report generation failed") from None
        try:
            save_report_json(inspection_id, report)
        except OSError:
            raise HTTPException(500, "Unable to save combined report") from None
        return report


# POST: create the combined report for a multi-image inspection
@app.post("/api/inspections/{inspection_id}/report/batch")
def generate_combined_report(inspection_id: int):
    return _batch_report_data(inspection_id, generate=True)


# GET the saved combined report
@app.get("/api/inspections/{inspection_id}/report/batch")
def get_combined_report(inspection_id: int):
    return _batch_report_data(inspection_id)


# Only one combined PDF is built at a time
_batch_pdf_lock = Lock()


# Build the combined PDF (one at a time, using a lock)
def _render_combined_pdf(inspection_id, report):
    try:
        return generate_batch_pdf(inspection_id, report, INSPECTION_OUTPUT_DIR, UPLOAD_DIR)
    except Exception:
        logger.exception("Combined PDF generation failed")
        raise HTTPException(500, "Unable to generate combined PDF") from None


# POST: build the combined PDF and save the report record in the database
@app.post("/api/inspections/{inspection_id}/report/batch/publish")
def publish_combined_report(inspection_id: int):
    # Reuse cached narrative if PDF or database persistence previously failed.
    report = _batch_report_data(inspection_id, generate=True)
    with _batch_pdf_lock:
        pdf = _render_combined_pdf(inspection_id, report)
        source = report["source_data"]
        with db_connection() as connection:
            try:
                cursor = connection.cursor()
                try:
                    cursor.execute("""
                    INSERT INTO Inspection_Reports
                        (inspection_id, total_issues, overall_safety_status, report_file)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        total_issues = %s, overall_safety_status = %s, report_file = %s
                """, (inspection_id, source["inspection_summary"]["potentially_blocked"],
                          source["overall_status"], f"reports/{pdf.name}",
                          source["inspection_summary"]["potentially_blocked"],
                          source["overall_status"], f"reports/{pdf.name}"))
                    connection.commit()
                finally:
                    cursor.close()
            except mysql.connector.Error:
                connection.rollback()
                logger.exception("Unable to save combined report reference")
                raise HTTPException(500, "Unable to save combined report reference") from None
    return {"report_status": "ready", "inspection_id": inspection_id,
            "pdf_url": f"/api/inspections/{inspection_id}/report/batch/pdf"}


# GET the combined PDF file
@app.get("/api/inspections/{inspection_id}/report/batch/pdf")
def download_combined_pdf(inspection_id: int):
    # Read only: never call Gemini or rerun Computer Vision.
    report = _batch_report_data(inspection_id)
    with _batch_pdf_lock:
        pdf = _render_combined_pdf(inspection_id, report)
        try:
            content = pdf.read_bytes()
        except OSError:
            raise HTTPException(500, "Unable to download combined PDF") from None
    return Response(content=content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="inspection_{inspection_id}_report.pdf"',
        "Cache-Control": "no-store"})


# ============================================================
# Frontend pages
# ============================================================

# report.html without an id opens the history page;
# with ?inspection_id=... it opens the report page
@app.get("/report.html", include_in_schema=False)
def report_page(inspection_id: str | None = None):
    from fastapi.responses import RedirectResponse
    if not inspection_id:
        return RedirectResponse(url="/history.html", status_code=307)
    return FileResponse(PROJECT_DIR / "frontend" / "report.html", media_type="text/html")


# Serve annotated inspection images
app.mount(
    "/inspection-images",
    StaticFiles(
        directory=str(INSPECTION_OUTPUT_DIR)
    ),
    name="inspection-images"
)

app.mount(
    "/",
    StaticFiles(
        directory=str(PROJECT_DIR / "frontend"),
        html=True
    ),
    name="frontend"
)


# Start the backend server
if __name__ == "__main__":

    app.state.db_password = getpass(
        "Enter MySQL password: "
    )

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000
    )