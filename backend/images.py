"""Image handling: checking uploaded images and reading saved image results.

Sections:
  1. Upload validation (size, format, EXIF rotation)
  2. Reading saved images + their analysis JSON for history and reports
"""

import json
import re
import warnings
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError


# ---------------------------------------------------------------
# 1. Upload validation
# ---------------------------------------------------------------

# Upload limits
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_BATCH_IMAGES = 10
MAX_BATCH_BYTES = 80 * 1024 * 1024
MAX_BATCH_PIXELS = 80_000_000
# JPEG, PNG and iPhone photos (HEIC; Pillow reports them as "HEIF")
SUPPORTED_FORMATS = {"JPEG", "PNG", "HEIF", "HEIC"}

try:
    from pillow_heif import register_heif_opener
except ImportError:
    HEIF_ENABLED = False
else:
    register_heif_opener()
    HEIF_ENABLED = True


class ImageUploadError(ValueError):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class PreparedImage:
    content: bytes
    extension: str
    source_format: str
    width: int
    height: int
    source_width: int
    source_height: int
    input_bytes: int


def prepare_image(file):
    """Read at most 20 MiB, decode fully, reject animations, fix EXIF orientation.

    JPEG/JFIF and ordinary RGB PNG retain their original bytes if no correction
    is required. Other inputs are normalized to RGB JPEG or lossless PNG.
    No resizing is performed; all detections refer to the stored image pixels.
    """
    data = file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageUploadError("Image exceeds 20 MB", 413)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as probe:
                fmt = probe.format
                sw, sh = probe.size
                if fmt not in SUPPORTED_FORMATS:
                    raise ImageUploadError("Unsupported image format. Use JPEG, PNG or HEIC.", 415)
                if sw <= 0 or sh <= 0 or sw * sh > MAX_IMAGE_PIXELS:
                    raise ImageUploadError("Image exceeds 40 megapixels", 413)
                if getattr(probe, "n_frames", 1) != 1:
                    raise ImageUploadError("Multi-frame and animated images are not supported", 415)
                probe.verify()
            with Image.open(BytesIO(data)) as source:
                source.load()
                orientation = source.getexif().get(274, 1)
                if fmt in {"JPEG", "PNG"} and orientation == 1 and source.mode == "RGB":
                    return PreparedImage(data, ".jpg" if fmt == "JPEG" else ".png", fmt, sw, sh, sw, sh, len(data))
                fixed = ImageOps.exif_transpose(source)
                w, h = fixed.size
                if fixed.mode in ("RGBA", "LA") or "transparency" in fixed.info:
                    rgba = fixed.convert("RGBA")
                    rgb = Image.new("RGB", rgba.size, "white")
                    rgb.paste(rgba, mask=rgba.getchannel("A"))
                else:
                    rgb = fixed.convert("RGB")
                out = BytesIO()
                if fmt == "PNG":
                    rgb.save(out, format="PNG")
                    extension = ".png"
                else:
                    rgb.save(out, format="JPEG", quality=95, subsampling=0)
                    extension = ".jpg"
                normalized = out.getvalue()
                if len(normalized) > MAX_IMAGE_BYTES:
                    raise ImageUploadError("Normalized image exceeds 20 MB", 413)
                return PreparedImage(normalized, extension, fmt, w, h, sw, sh, len(data))
    except ImageUploadError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageUploadError("Image dimensions exceed the safety limit", 413) from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError):
        raise ImageUploadError("Invalid image file") from None


# ---------------------------------------------------------------
# 2. Saved images (no AI is re-run here)
# ---------------------------------------------------------------

# Summary counters stored in every analysis JSON
SUMMARY_FIELDS = (
    'total_safety_objects', 'total_obstacles', 'potentially_blocked',
    'requires_review', 'no_obstruction_detected', 'total_review_alerts',
)
STATUSES = {'Potentially Blocked', 'Requires Review', 'No Obstruction Detected'}


# Read all images of one inspection from the database
def read_saved_images(connection, inspection_id, output_dir, upload_dir):
    """Load all image-level evidence for an inspection in a single zone.

    Older multi-zone demo records and duplicate/missing analyses are rejected
    rather than being presented as a valid multi-image inspection.
    """
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute('''
            SELECT i.inspection_id, i.inspection_date, i.inspection_status,
                   b.building_id, b.building_name, b.building_type,
                   b.building_address, ins.full_name AS inspector_name,
                   z.zone_id, z.zone_name, z.floor_number,
                   img.image_id, img.image_path,
                   ai.analysis_id, ai.safety_status
            FROM Inspection i
            JOIN Building b ON b.building_id = i.building_id
            JOIN Inspector ins ON ins.inspector_id = i.inspector_id
            LEFT JOIN Images img ON img.inspection_id = i.inspection_id
            LEFT JOIN Zone z ON z.zone_id = img.zone_id AND z.building_id = i.building_id
            LEFT JOIN AI_Analysis ai ON ai.image_id = img.image_id
            WHERE i.inspection_id = %s
            ORDER BY img.image_id, ai.analysis_id
        ''', (inspection_id,))
        rows = cursor.fetchall()
    finally:
        cursor.close()

    return read_saved_rows(rows, inspection_id, output_dir, upload_dir)


# Check the saved files and add up the counts of all images
def read_saved_rows(rows, inspection_id, output_dir, upload_dir):
    """Validate and aggregate rows already retrieved by a history query."""
    if not rows or not any(row.get('image_id') is not None for row in rows):
        raise HTTPException(404, 'Inspection images not found')
    zone_ids = {row.get('zone_id') for row in rows}
    image_ids = {row.get('image_id') for row in rows}
    if (None in zone_ids or len(zone_ids) != 1 or None in image_ids
            or len(image_ids) != len(rows)
            or any(row.get('analysis_id') is None for row in rows)):
        raise HTTPException(409, 'Inspection has inconsistent or unsupported image records')

    output_dir, upload_dir = Path(output_dir), Path(upload_dir)
    images = []
    seen = set()
    for row in rows:
        filename = Path(row.get('image_path') or '').name
        if (not re.fullmatch(r'[0-9a-f]{32}\.(jpg|png)', filename)
                or filename in seen):
            raise HTTPException(409, 'Invalid saved image reference')
        seen.add(filename)
        stem = Path(filename).stem
        annotation = f'{stem}_inspection.jpg'
        json_path = output_dir / f'{stem}_inspection.json'
        if not json_path.is_file() or not (output_dir / annotation).is_file():
            raise HTTPException(404, 'Saved inspection evidence not found')
        try:
            analysis = json.loads(json_path.read_text(encoding='utf-8'))
            summary = analysis['inspection_summary']
            if (analysis['image_name'] != filename
                    or analysis['annotated_filename'] != annotation
                    or analysis['overall_status'] != row['safety_status']
                    or analysis['overall_status'] not in STATUSES
                    or analysis['analysis_status'] != 'completed'
                    or any(type(summary[k]) is not int or summary[k] < 0 for k in SUMMARY_FIELDS)
                    or any(type(analysis[k]) is not int or analysis[k] <= 0 for k in ('image_width', 'image_height'))
                    or not isinstance(analysis['safety_analysis'], list)
                    or not isinstance(analysis['review_alerts'], list)
                    or type(analysis['requires_manual_review']) is not bool):
                raise ValueError('Invalid saved analysis')
        except (OSError, ValueError, KeyError, TypeError):
            raise HTTPException(409, 'Saved inspection results are inconsistent') from None
        images.append({
            'image_id': row['image_id'], 'analysis_id': row['analysis_id'],
            'stored_filename': filename, 'analysis_results': analysis,
            'annotated_image_url': '/inspection-images/' + annotation,
            'original_image_available': (upload_dir / filename).is_file(),
            'original_image_url': f'/api/inspections/{inspection_id}/images/{row["image_id"]}/image',
        })

    # These are counts of image-level observations, not unique physical objects.
    analyses = [item['analysis_results'] for item in images]
    summary = {key: sum(a['inspection_summary'][key] for a in analyses) for key in SUMMARY_FIELDS}
    blocked = any(a['overall_status'] == 'Potentially Blocked' or a['inspection_summary']['potentially_blocked'] for a in analyses)
    review = any(a['overall_status'] == 'Requires Review' or a['requires_manual_review'] or a['review_alerts'] or not a['safety_analysis'] for a in analyses)
    status = 'Potentially Blocked' if blocked else 'Requires Review' if review else 'No Obstruction Detected'
    metadata = {key: rows[0].get(key) for key in (
        'inspection_id', 'inspection_date', 'inspection_status', 'building_id',
        'building_name', 'building_type', 'building_address', 'inspector_name',
        'zone_id', 'zone_name', 'floor_number',
    )}
    return {'inspection': metadata, 'image_count': len(images), 'images': images,
            'inspection_summary': summary, 'overall_status': status,
            'requires_manual_review': bool(blocked or review),
            'count_basis': 'image_observations_not_unique_objects'}
