"""Everything about saved reports: the JSON files and the PDF files.

Sections:
  1. Saving / loading the Gemini report JSON
  2. Single-image PDF (one A4 page)
  3. Multi-image (batch) PDF
"""

import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas


# All report files (JSON + PDF) are saved in backend/reports/
REPORTS_DIR = Path(__file__).resolve().parent / "reports"


# ---------------------------------------------------------------
# 1. Report JSON (saved once, reused later instead of calling Gemini again)
# ---------------------------------------------------------------

def save_report_json(inspection_id, generated_report):
    """Save the report JSON safely (write to a temp file, then rename)."""

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    report_path = (
        REPORTS_DIR /
        f"inspection_{inspection_id}_report.json"
    )

    temp_path = REPORTS_DIR / f"{uuid4().hex}.tmp"

    try:

        with temp_path.open("w", encoding="utf-8") as file:

            json.dump(
                generated_report,
                file,
                indent=4,
                ensure_ascii=False
            )

        temp_path.replace(report_path)

    finally:

        temp_path.unlink(missing_ok=True)

    return report_path


def load_report_json(inspection_id):
    """Return the saved report JSON, or None if it was never generated."""

    report_path = (
        REPORTS_DIR /
        f"inspection_{inspection_id}_report.json"
    )

    if not report_path.is_file():
        return None

    with report_path.open("r", encoding="utf-8") as file:

        return json.load(file)


# ---------------------------------------------------------------
# Colors, page layout and small text helpers (used by both PDFs)
# ---------------------------------------------------------------


GREEN = colors.HexColor('#174C43')
INK = colors.HexColor('#202F2C')
MUTED = colors.HexColor('#52635E')
LINE = colors.HexColor('#D7E1DC')
PALE = colors.HexColor('#EDF4F0')
PAPER = colors.HexColor('#F7F9F7')
RED = colors.HexColor('#A23B32')
AMBER = colors.HexColor('#805B16')
REG = 'Helvetica'
BOLD = 'Helvetica-Bold'
W, H = A4
M = 32
R = W - M
CW = R - M
PRIORITY = {'Potentially Blocked': 0, 'Requires Review': 1,
            'No Obstruction Detected': 2}


# Show dates in Saudi time (UTC+3)
def format_report_date(value):
    if not value:
        return 'Not available'
    try:
        date = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if date.tzinfo is not None:
            date = date.astimezone(timezone(timedelta(hours=3)))
            return date.strftime('%d %b %Y, %H:%M') + ' (UTC+03:00)'
        return date.strftime('%d %b %Y, %H:%M')
    except (ValueError, TypeError):
        return str(value)


# Clean a value for printing (empty -> "Not available")
def _text(value):
    if value is None or value == '':
        return 'Not available'
    value = ' '.join(str(value).split())
    for old, new in [('–', '-'), ('—', '-'), ('“', '"'), ('”', '"'),
                     ('’', "'"), ('‘', "'"), ('…', '...')]:
        value = value.replace(old, new)
    return value


# Readable class name, e.g. "fire_extinguisher" -> "Fire Extinguisher"
def _name(value):
    return _text(value).replace('_', ' ').title()


# Normalized key used to match objects with Gemini findings
def _key(value):
    return ' '.join(re.findall(r'[a-z0-9]+', str(value).lower()))


# Red / amber / green for each status
def _status_color(status):
    return {'Potentially Blocked': RED, 'Requires Review': AMBER,
            'No Obstruction Detected': GREEN}.get(status, MUTED)


# Short evidence line for one detected object
def _evidence(obj):
    reason = _text(obj.get('status_reason'))
    labels = list(dict.fromkeys(
        str(item['obstacle_class'])
        for item in obj.get('significant_obstacles', [])
        if isinstance(item, dict) and item.get('obstacle_class')
    ))
    if labels and obj.get('status') == 'Potentially Blocked':
        if 'significant overlap with the estimated access region' in reason.lower():
            reason = 'Estimated access-region overlap.'
        reason += ' Candidates: ' + ', '.join(labels) + '.'
    return reason


# Default action when Gemini gave no finding for an object
def _fallback_action(obj):
    status = obj.get('status')
    reason = _text(obj.get('status_reason')).lower()
    if status == 'Potentially Blocked':
        return 'Verify access on site; clear only confirmed obstructions.'
    if status == 'Requires Review' and 'visibility' in reason:
        return 'Verify sign visibility and line of sight on site.'
    if status == 'Requires Review':
        return 'Inspect the reported condition on site and resolve uncertainty.'
    return 'Confirm actual conditions during the physical inspection.'


# Verification action for one object (from Gemini, or the fallback)
def _finding_action(obj, objects, findings):
    """Use a Gemini action only for an unambiguous class/confidence match.

    No new IDs or matching fields are required from the existing schema.
    Repeated classes use conservative, status-based actions instead.
    """
    key = _key(obj.get('detected_class', ''))
    if not key or sum(_key(o.get('detected_class', '')) == key
                      for o in objects) != 1:
        return _fallback_action(obj)
    matches = []
    for finding in findings:
        title = _key(finding.get('title', ''))
        if f' {key} ' not in f' {title} ':
            continue
        note = str(finding.get('confidence_note') or '')
        percentage = re.search(r'(\d+(?:\.\d+)?)\s*%', note)
        if not percentage:
            continue
        if abs(float(percentage.group(1)) - float(obj['confidence_score']) * 100) > 0.011:
            continue
        if obj['status'].lower() not in str(finding.get('observed_result', '')).lower():
            continue
        if finding.get('recommendation'):
            matches.append(finding['recommendation'])
    return matches[0] if len(matches) == 1 else _fallback_action(obj)


# Verification action for a review alert
def _alert_action(alert):
    name = _key(alert.get('alert_type', ''))
    if 'missing emergency exit' in name:
        return 'Verify emergency exit presence and accessibility on site.'
    if 'no safety objects detected' in name:
        return 'Obtain additional visual evidence or inspect the area on site.'
    return 'Verify the reported condition on site.'


# ---------------------------------------------------------------
# Drawing helpers shared by both PDFs
# (all positions use "top" = distance from the top of the page)
# ---------------------------------------------------------------

class _Page:
    """Small wrapper around the reportlab canvas with the drawing tools we use."""

    def __init__(self, c):
        self.c = c
        self.shortened = False  # becomes True if any text had to be cut

    def rect(self, x, top, w, h, fill):
        self.c.setFillColor(fill)
        self.c.rect(x, H-top-h, w, h, stroke=0, fill=1)

    def rule(self, top, x=M, end=R, color=LINE, weight=0.65):
        self.c.setStrokeColor(color)
        self.c.setLineWidth(weight)
        self.c.line(x, H-top, end, H-top)

    def text(self, x, top, value, size=9, font=REG, color=INK):
        self.c.setFillColor(color)
        self.c.setFont(font, size)
        self.c.drawString(x, H-top-size, _text(value))

    def right(self, x, top, value, size=9, font=REG, color=INK):
        self.c.setFillColor(color)
        self.c.setFont(font, size)
        self.c.drawRightString(x, H-top-size, _text(value))

    def wrapped(self, x, top, value, width, size=9, leading=12,
                max_lines=2, font=REG, color=INK):
        """Write text on several lines; cut it with "..." after max_lines."""
        value = _text(value)
        lines = []
        line = ''
        for word in value.split():
            candidate = (line + ' ' + word).strip()
            if stringWidth(candidate, font, size) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
                line = ''
            # A very long word is split so it stays inside its column
            while stringWidth(word, font, size) > width:
                cut = 1
                while cut < len(word) and stringWidth(word[:cut+1], font, size) <= width:
                    cut += 1
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        if line:
            lines.append(line)
        if len(lines) > max_lines:
            self.shortened = True
            lines = lines[:max_lines]
            last = lines[-1]
            while last and stringWidth(last + '...', font, size) > width:
                last = last[:-1]
            lines[-1] = last.rstrip() + '...'
        for i, line in enumerate(lines):
            self.text(x, top + i*leading, line, size, font, color)
        return len(lines)*leading

    def label(self, x, top, value):
        self.text(x, top, value, 8, BOLD, MUTED)


def _draw_header(p, inspection_id, title, subtitle):
    """Green band, RASD name, inspection number and page title."""
    p.rect(0, 0, W, 7, GREEN)
    p.text(M, 24, 'RASD', 21, BOLD, GREEN)
    p.text(M+74, 33, ' /  SMART SAFETY INSPECTION', 8, BOLD, MUTED)
    p.right(R, 29, f'RASD-INS-{inspection_id}', 10, BOLD, GREEN)
    p.right(R, 43, 'PRELIMINARY ASSESSMENT', 7.5, REG, MUTED)
    p.text(M, 60, title, 26, BOLD, INK)
    p.text(M, 92, subtitle, 9, REG, MUTED)
    p.rule(111, color=GREEN, weight=1.4)


def _draw_details(p, inspection, top=122):
    """Building, zone, date, type, location and inspector in 2 rows x 3 columns."""
    meta = [('BUILDING', inspection.get('building_name')),
            ('INSPECTION ZONE', f"{_text(inspection.get('zone'))} / Floor {_text(inspection.get('floor'))}"),
            ('INSPECTED AT', format_report_date(inspection.get('inspection_date'))),
            ('BUILDING TYPE', inspection.get('building_type')),
            ('LOCATION', inspection.get('building_location')),
            ('INSPECTOR', inspection.get('inspector_name'))]
    colw = CW/3
    for i, (name, value) in enumerate(meta):
        x = M + (i%3)*colw
        row_top = top + (i//3)*36
        p.label(x, row_top, name)
        p.wrapped(x, row_top+12, value, colw-12, 9.5, 10.5, 2, BOLD)
    p.rule(top+72)


def _draw_metrics(p, summary, top):
    """Row of six counters (numbers come from the CV results, not from Gemini)."""
    metrics = [('SAFETY OBJECTS', summary['total_safety_objects']),
               ('CANDIDATE OBSTACLES', summary['total_obstacles']),
               ('POTENTIALLY BLOCKED', summary['potentially_blocked']),
               ('OBJECTS TO REVIEW', summary['requires_review']),
               ('NO OBSTRUCTION', summary['no_obstruction_detected']),
               ('REVIEW ALERTS', summary['total_review_alerts'])]
    p.rect(M, top, CW, 55, PALE)
    for i, (name, value) in enumerate(metrics):
        x = M + 10 + i*CW/6
        color = RED if i == 2 and value else AMBER if i in (3,5) and value else GREEN
        p.text(x, top+5, str(value).zfill(2), 23, BOLD, color)
        p.wrapped(x, top+34, name, CW/6-13, 7, 8, 2, BOLD, MUTED)


def _load_evidence_image(annotated_path, original_path, size, max_side=None):
    """Prefer the clean original photo (boxes are then drawn by us).

    If the original is missing or its size does not match the analysis,
    the saved annotated image is used instead. max_side makes big photos
    smaller so the PDF file stays small.
    """
    reader = ImageReader(str(annotated_path))
    clean = False
    if original_path is not None and Path(original_path).is_file():
        try:
            import cv2
            from io import BytesIO
            image = cv2.imread(str(original_path))
            if image is not None and (image.shape[1], image.shape[0]) == size:
                if max_side and max(image.shape[:2]) > max_side:
                    factor = max_side / max(image.shape[:2])
                    new_size = (round(image.shape[1]*factor), round(image.shape[0]*factor))
                    image = cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)
                ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 92])
                if ok:
                    reader = ImageReader(BytesIO(encoded.tobytes()))
                    clean = True
        except (ImportError, OSError, ValueError):
            pass
    return reader, clean


def _draw_evidence(p, reader, clean, size, objects, source, top, width, height):
    """Draw the photo in a panel, with numbered boxes when the photo is clean.

    size is the photo size used by the AI (box coordinates are in these pixels).
    """
    c = p.c
    iw, ih = size
    p.rect(M, top, width, height, PAPER)
    scale = min((width-8)/iw, (height-8)/ih)
    dw, dh = iw*scale, ih*scale
    ix = M+(width-dw)/2
    iy = H-top-(height+dh)/2
    c.drawImage(reader, ix, iy, width=dw, height=dh, mask='auto')
    if clean:
        # Box coordinates are in original pixels; numbers match the findings table
        def bounds(obj):
            try:
                x,y,bw,bh = (float(obj[k]) for k in ('bbox_x','bbox_y','bbox_width','bbox_height'))
                import math
                if not all(math.isfinite(v) for v in (x,y,bw,bh)) or bw<=0 or bh<=0: return None
                l,t=max(0,x),max(0,y); r,b=min(iw,x+bw),min(ih,y+bh)
                if r<=l or b<=t: return None
                return (ix+l*scale, iy+dh-b*scale, (r-l)*scale, (b-t)*scale)
            except (TypeError, KeyError, ValueError): return None
        def outline(obj, color, dashed=False):
            box = bounds(obj)
            if box:
                c.setStrokeColor(color); c.setLineWidth(1.05 if dashed else 1.5)
                c.setDash(3,2) if dashed else c.setDash()
                c.rect(*box, stroke=1, fill=0); c.setDash()
            return box
        for obj in objects:
            if obj.get('access_region'): outline(obj['access_region'], _status_color(obj['status']), True)
        for obj in source.get('obstacles', []): outline(obj, colors.HexColor('#287DB7'))
        for obj in source.get('conflicting_detections', []): outline(obj, colors.HexColor('#8959B5'), True)
        label_rects = []
        for i,obj in enumerate(objects,1):
            color = _status_color(obj['status']); box = outline(obj,color)
            if not box: continue
            bx,by,bw,bh = box; tag=f'{i:02d}'; tw=stringWidth(tag,BOLD,8)+7; th=12
            options=[(bx,by+bh),(bx,by+bh-th),(bx+bw-tw,by),(bx,by)]
            for lx,ly in options:
                lx=max(ix,min(ix+dw-tw,lx)); ly=max(iy,min(iy+dh-th,ly))
                if any(lx<ax+aw and lx+tw>ax and ly<ay+ah and ly+th>ay for ax,ay,aw,ah in label_rects): continue
                c.setFillColor(color); c.rect(lx,ly,tw,th,stroke=0,fill=1)
                c.setFont(BOLD,8); c.setFillColor(colors.white); c.drawString(lx+3,ly+3,tag)
                label_rects.append((lx,ly,tw,th)); break
    panel_end = top + height
    if clean:
        p.text(M, panel_end+4, 'Numbered: safety objects  |  Blue: candidate obstacles', 7.1, REG, MUTED)
        p.text(M, panel_end+13, 'Dashed: estimated access region  |  Purple: conflicts', 7.1, REG, MUTED)
    else:
        p.text(M, panel_end+5, 'Saved annotated image (original unavailable or dimensions differ)', 7.1, REG, MUTED)
    return panel_end


def _draw_findings_table(p, rows, top, row_h, first_number=1):
    """Findings table. rows = [(object, action on site), ...]. Returns the bottom."""
    widths = [117, 70, 172, CW-117-70-172]
    xs = [M, M+widths[0], M+sum(widths[:2]), M+sum(widths[:3])]
    if not rows:
        p.rect(M, top, CW, 66, PAPER)
        p.rect(M, top, 3, 66, AMBER)
        p.text(M+12, top+9, 'No object-level findings', 12, BOLD, AMBER)
        p.wrapped(M+12, top+28, 'The submitted image does not provide sufficient evidence to assess safety equipment or access conditions.', CW-24, 9.5, 12, 2)
        p.rule(top+66)
        return top+66
    p.rect(M, top, CW, 22, GREEN)
    for x, name in zip(xs, ['OBJECT / STATUS', 'CONFIDENCE', 'VISUAL ASSESSMENT', 'ACTION ON SITE']):
        p.text(x+6, top+6, name, 7.5, BOLD, colors.white)
    for i, (obj, action) in enumerate(rows):
        row_top = top+22+i*row_h
        if i%2 == 0:
            p.rect(M, row_top, CW, row_h, PAPER)
        p.wrapped(xs[0]+6, row_top+6, f'{first_number+i:02d}  '+_name(obj['detected_class']),
                  widths[0]-12, 9.2, 9.5, 2, BOLD)
        p.wrapped(xs[0]+6, row_top+(23 if row_h == 42 else 29), obj['status'], widths[0]-12,
                  7.8, 9, 2, BOLD, _status_color(obj['status']))
        p.text(xs[1]+6, row_top+7, f"{float(obj['confidence_score'])*100:.2f}%", 10, BOLD)
        p.wrapped(xs[2]+6, row_top+6, _evidence(obj), widths[2]-12,
                  8.6, 11, min(5, (row_h-10)//11))
        p.wrapped(xs[3]+6, row_top+6, action,
                  widths[3]-12, 8.6, 11, min(5, (row_h-10)//11))
        p.rule(row_top+row_h)
    return top+22+len(rows)*row_h


def _draw_footer(p, needs_review, source, generated_line, page_label):
    """Review flag, disclaimer, model release and page number."""
    p.rule(766, color=GREEN, weight=1.2)
    p.text(M, 774, 'INSPECTOR VERIFICATION REQUIRED' if needs_review else 'MANUAL REVIEW NOT FLAGGED',
           9, BOLD, GREEN)
    p.wrapped(M, 790, 'Preliminary image-based assessment. Image overlap does not establish physical obstruction or clearance; compliance requires on-site verification.',
              CW, 8, 10, 2, REG, MUTED)
    release = (source.get('model_provenance') or {}).get('release_id')
    lineage = f"CV release: {release[:16]} | Contract {source.get('contract_version','unknown')}" if release else 'CV release: not recorded (legacy)'
    p.wrapped(M, 810, lineage, CW-40, 7, 8, 1, REG, MUTED)
    p.wrapped(M, 820, generated_line, CW-40, 7, 8, 1, REG, MUTED)
    p.right(R, 815, page_label, 8, BOLD, GREEN)


def _save_pdf_atomically(inspection_id, draw):
    """Draw into a temp file, then rename it to inspection_<id>_report.pdf."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = REPORTS_DIR / f'inspection_{inspection_id}_report.pdf'
    temp_path = REPORTS_DIR / f'{uuid4().hex}.tmp'
    try:
        c = canvas.Canvas(str(temp_path), pagesize=A4, pageCompression=1)
        c.setTitle(f'RASD Safety Inspection Report - {inspection_id}')
        c.setAuthor('RASD | Smart Safety Inspection')
        draw(c)
        c.save()
        temp_path.replace(pdf_path)
    finally:
        temp_path.unlink(missing_ok=True)
    return pdf_path


# ---------------------------------------------------------------
# 2. Single-image PDF (one A4 page)
# ---------------------------------------------------------------

def generate_report_pdf(inspection_id, generated_report, annotated_image_path, *, original_image_path=None, analysis_results=None):
    """Draw the one-page PDF for a single-image inspection and return its path."""
    inspection = generated_report['inspection']
    content = generated_report['content']
    source = analysis_results if analysis_results is not None else generated_report['source_data']
    summary = source['inspection_summary']
    objects = list(source['safety_analysis'])
    findings = list(content['findings'])
    alerts = list(source['review_alerts'])
    ordered = sorted(objects, key=lambda obj: PRIORITY.get(obj['status'], 9))
    max_rows = 4
    shown = ordered[:max_rows]
    count = len(shown)
    panel_h = {0: 302, 1: 280, 2: 250, 3: 224, 4: 214}[count]
    row_h = {0: 0, 1: 70, 2: 62, 3: 50, 4: 42}[count]
    status = source['overall_status']
    needs_review = (bool(source['requires_manual_review'])
                    or bool(content['inspector_review_required'])
                    or bool(alerts) or not objects
                    or any(o['status'] in ('Potentially Blocked', 'Requires Review')
                           for o in objects))
    image_path = Path(annotated_image_path)
    if not image_path.is_file():
        raise FileNotFoundError(f'Annotated image not found: {image_path}')
    size = (source.get('image_width'), source.get('image_height'))
    reader, clean = _load_evidence_image(image_path, original_image_path, size)
    if not clean:
        size = reader.getSize()

    def draw(c):
        p = _Page(c)
        _draw_header(p, inspection_id, 'Visual safety assessment',
                     'Safety inspection report  /  Single-page summary')
        _draw_details(p, inspection)
        _draw_metrics(p, summary, 203)

        # Left: photo. Right: overall status, summary and alerts.
        leftw = 308
        rx = M+leftw+14
        rw = R-rx
        p.text(M, 272, 'VISUAL EVIDENCE', 9, BOLD, GREEN)
        p.text(rx, 272, 'ASSESSMENT', 9, BOLD, GREEN)
        panel_end = _draw_evidence(p, reader, clean, size, ordered, source, 288, leftw, panel_h)

        status_h = p.wrapped(rx, 288, status, rw, 17, 19, 2, BOLD, _status_color(status))
        ai_top = 288 + status_h + 6
        ai_h = p.wrapped(rx, ai_top, 'AI summary: '+_text(content['overall_status']), rw,
                         8.2, 10, 2, BOLD, MUTED)
        overview_top = ai_top + ai_h + 9
        overview_h = p.wrapped(rx, overview_top, content['executive_summary'], rw, 10, 12.5, 4)
        alerts_rule = max(404, overview_top+overview_h+9)
        _draw_alerts(p, rx, rw, alerts_rule, panel_end,
                     [(a.get('reason') or a.get('alert_type'), _alert_action(a)) for a in alerts],
                     '+{} additional alerts in web report')
        section_top = panel_end+23
        p.rule(section_top, color=GREEN, weight=1.0)

        # Findings table (CV status and confidence; actions from Gemini when they match)
        p.text(M, section_top+6, 'Findings & verification actions', 16, BOLD, INK)
        if shown:
            p.right(R, section_top+12, 'Confidence = object detection', 8, REG, MUTED)
        table_top = section_top+30
        rows = [(obj, _finding_action(obj, objects, findings)) for obj in shown]
        table_end = _draw_findings_table(p, rows, table_top, row_h)
        note_top = table_end+6
        if len(ordered) > max_rows:
            p.shortened = True
            p.text(M, note_top, f'Showing {len(shown)} of {len(ordered)} findings; details abbreviated. See the full web report.', 8, BOLD, MUTED)
        elif p.shortened:
            p.text(M, note_top, 'Some details are abbreviated; see the full electronic report.', 8, REG, MUTED)

        _draw_footer(p, needs_review, source,
                     f"Generated {format_report_date(generated_report.get('generated_at'))} | {generated_report.get('model', 'Not available')}",
                     '01 / 01')
        c.showPage()

    return _save_pdf_atomically(inspection_id, draw)


def _draw_alerts(p, x, width, top, bottom, alerts, more_text):
    """Review alerts under the assessment: [(reason, action), ...] while space allows."""
    p.rule(top, x)
    p.label(x, top+8, 'REVIEW ALERTS / VERIFICATION')
    if not alerts:
        p.wrapped(x, top+22, 'No automated review alerts were reported.', width, 9, 12, 2)
        return
    alert_top = top+21
    shown_alerts = 0
    for reason, action in alerts[:2]:
        if alert_top+40 > bottom+3:
            break
        reason_h = p.wrapped(x, alert_top, reason, width, 8.3, 9.6, 2, REG, AMBER)
        action_h = p.wrapped(x, alert_top+reason_h+2, action, width, 7.7, 9, 2, BOLD, INK)
        shown_alerts += 1
        alert_top += reason_h+action_h+7
    if len(alerts) > shown_alerts:
        p.shortened = True
        if alert_top+8 <= bottom+12:
            p.text(x, alert_top, more_text.format(len(alerts)-shown_alerts), 7.5, BOLD, AMBER)


# ---------------------------------------------------------------
# 3. Multi-image (batch) PDF
#    Page 1: summary of the whole inspection + table of all images
#    Then one page per image (same design as the single-image PDF)
# ---------------------------------------------------------------

FIRST_PAGE_ROWS = 4   # findings that fit under the photo on an image page
MORE_PAGE_ROWS = 12   # findings on each extra page if an image has many objects
BATCH_ROW_H = 58


def _image_pages(rows_count):
    """How many pages one image needs (extra pages only for many findings)."""
    extra = max(0, rows_count - FIRST_PAGE_ROWS)
    return 1 + -(-extra // MORE_PAGE_ROWS)


def generate_batch_pdf(inspection_id, report, output_dir, upload_dir=None):
    """Build the PDF for a multi-image inspection. No findings are cut."""
    source, content, meta = report['source_data'], report['content'], report['inspection']
    if report['report_type'] != 'batch-v1' or str(meta['inspection_id']) != str(inspection_id):
        raise ValueError('Invalid batch report reference')

    # Prepare every image page first so we know the total page count
    pages = []
    for item in source['images']:
        analysis = item['analysis_results']
        image_id = item['image_id']
        stem = Path(item['stored_filename']).stem
        annotated = Path(output_dir) / f'{stem}_inspection.jpg'
        original = Path(upload_dir) / item['stored_filename'] if upload_dir else None
        size = (analysis.get('image_width'), analysis.get('image_height'))
        reader, clean = _load_evidence_image(annotated, original, size, max_side=1400)
        if not clean:
            size = reader.getSize()
        findings = [f for f in content['findings'] if f['image_id'] == image_id]
        findings.sort(key=lambda f: PRIORITY.get(f['evidence'].get('status'), 9))
        alerts = [a for a in content['alerts'] if a['image_id'] == image_id]
        pages.append({'item': item, 'analysis': analysis, 'reader': reader, 'clean': clean,
                      'size': size, 'findings': findings, 'alerts': alerts})
    total = 1 + sum(_image_pages(len(page['findings'])) for page in pages)
    generated = f"Generated {format_report_date(report.get('generated_at'))} | {report.get('model', 'Not available')}"
    first_release = source['images'][0]['analysis_results'] if source['images'] else {}

    def draw(c):
        number = 1
        _draw_batch_summary(_Page(c), inspection_id, source, content, meta, pages,
                            first_release, generated, f'01 / {total:02d}')
        c.showPage()
        for page in pages:
            number += 1
            number = _draw_batch_image(c, inspection_id, meta, page, len(pages),
                                       generated, number, total)

    return _save_pdf_atomically(inspection_id, draw)


def _draw_batch_summary(p, inspection_id, source, content, meta, pages, release_source, generated, page_label):
    """Page 1: inspection details, totals, overall assessment and the image table."""
    count = source['image_count']
    _draw_header(p, inspection_id, 'Visual safety assessment',
                 f'Safety inspection report  /  Multi-image summary  /  {count} images')
    _draw_details(p, meta)
    _draw_metrics(p, source['inspection_summary'], 203)

    # Left: overall result. Right: limitations from the report.
    leftw = 308
    rx = M+leftw+14
    rw = R-rx
    status = source['overall_status']
    p.text(M, 272, 'OVERALL ASSESSMENT', 9, BOLD, GREEN)
    status_h = p.wrapped(M, 288, status, leftw, 17, 19, 1, BOLD, _status_color(status))
    ai_h = p.wrapped(M, 288+status_h+4, 'AI summary: '+_text(content['overall_status']),
                     leftw, 8.2, 10, 1, BOLD, MUTED)
    summary_top = 288+status_h+4+ai_h+7
    summary_h = p.wrapped(M, summary_top, content['executive_summary'], leftw, 10, 12.5, 3)
    p.wrapped(M, summary_top+summary_h+4, content['conclusion'], leftw, 9, 11.5, 2, REG, MUTED)
    p.text(rx, 272, 'LIMITATIONS', 9, BOLD, GREEN)
    limit_top = 288
    for line in content['alerts_and_limitations'][:3]:
        limit_top += p.wrapped(rx, limit_top, '- '+_text(line), rw, 8.3, 10.5, 3, REG, INK) + 5

    # Table with one row per image
    section_top = 384
    p.rule(section_top, color=GREEN, weight=1.0)
    p.text(M, section_top+6, 'Images in this inspection', 16, BOLD, INK)
    p.right(R, section_top+12, 'Counts per image', 8, REG, MUTED)
    table_top = section_top+30
    row_h = min(34, (754-table_top-22)/max(1, len(pages)))
    columns = [('IMAGE', 120), ('STATUS', 150), ('OBJECTS', 58), ('BLOCKED', 58),
               ('TO REVIEW', 58), ('ALERTS', 46), ('PAGE', CW-490)]
    p.rect(M, table_top, CW, 22, GREEN)
    x = M
    xs = []
    for name, width in columns:
        xs.append(x)
        p.text(x+6, table_top+6, name, 7.5, BOLD, colors.white)
        x += width
    page_number = 2
    for i, page in enumerate(pages):
        analysis, item = page['analysis'], page['item']
        summary = analysis['inspection_summary']
        row_top = table_top+22+i*row_h
        if i%2 == 0:
            p.rect(M, row_top, CW, row_h, PAPER)
        # Small preview of the photo
        thumb_h = row_h-6
        iw, ih = page['reader'].getSize()
        thumb_w = min(44, thumb_h*iw/ih)
        p.c.drawImage(page['reader'], xs[0]+6, H-row_top-3-thumb_h, width=thumb_w, height=thumb_h, mask='auto')
        middle = row_top + row_h/2 - 5
        p.text(xs[0]+56, middle-4, f"Image {item['image_number']:02d}", 9, BOLD)
        p.text(xs[0]+56, middle+7, f"ID {item['image_id']}", 7, REG, MUTED)
        p.text(xs[1]+6, middle, analysis['overall_status'], 8.6, BOLD, _status_color(analysis['overall_status']))
        values = [summary['total_safety_objects'], summary['potentially_blocked'],
                  summary['requires_review'], summary['total_review_alerts']]
        for col, value in zip(xs[2:6], values):
            p.text(col+6, middle-1, str(value), 10, BOLD)
        p.text(xs[6]+6, middle, f'{page_number:02d}', 9, BOLD, GREEN)
        page_number += _image_pages(len(page['findings']))
        p.rule(row_top+row_h)

    needs_review = (bool(source['requires_manual_review'])
                    or bool(content['inspector_review_required']))
    _draw_footer(p, needs_review, release_source, generated, page_label)


def _draw_batch_image(c, inspection_id, meta, page, image_total, generated, number, total):
    """One image page (plus extra pages if needed). Returns the last page number."""
    item, analysis = page['item'], page['analysis']
    findings, alerts = page['findings'], page['alerts']
    summary = analysis['inspection_summary']
    status = analysis['overall_status']
    objects = [f['evidence'] for f in findings]
    rows = [(f['evidence'], f['recommendation']) for f in findings]
    needs_review = (bool(analysis['requires_manual_review']) or bool(alerts) or not objects
                    or any(o['status'] in ('Potentially Blocked', 'Requires Review') for o in objects))
    title = f"Image {item['image_number']:02d} of {image_total:02d}"
    subtitle = (f"{_text(meta.get('zone'))} / Floor {_text(meta.get('floor'))}  /  Image ID {item['image_id']}"
                f"  /  {analysis.get('image_width')} x {analysis.get('image_height')} px")

    p = _Page(c)
    _draw_header(p, inspection_id, title, subtitle)
    _draw_metrics(p, summary, 122)

    # Photo size depends on how many table rows must fit below it
    first_rows = rows[:FIRST_PAGE_ROWS]
    table_h = 22+len(first_rows)*BATCH_ROW_H if first_rows else 66
    section_top = 760-14-table_h-30
    panel_end = min(section_top-23, 207+320)
    section_top = panel_end+23

    leftw = 308
    rx = M+leftw+14
    rw = R-rx
    p.text(M, 191, 'VISUAL EVIDENCE', 9, BOLD, GREEN)
    p.text(rx, 191, 'ASSESSMENT', 9, BOLD, GREEN)
    _draw_evidence(p, page['reader'], page['clean'], page['size'], objects, analysis,
                   207, leftw, panel_end-207)

    status_h = p.wrapped(rx, 207, status, rw, 17, 19, 2, BOLD, _status_color(status))
    counts = (f"{summary['total_safety_objects']} safety object(s): "
              f"{summary['potentially_blocked']} potentially blocked, "
              f"{summary['requires_review']} to review, "
              f"{summary['no_obstruction_detected']} with no obstruction detected.")
    counts_h = p.wrapped(rx, 207+status_h+6, counts, rw, 9.5, 12, 4)
    alerts_rule = max(300, 207+status_h+6+counts_h+12)
    _draw_alerts(p, rx, rw, alerts_rule, panel_end,
                 [(a['evidence'].get('reason') or a['evidence'].get('alert_type'), a['recommendation'])
                  for a in alerts],
                 '+{} additional alerts in web report')

    p.rule(section_top, color=GREEN, weight=1.0)
    p.text(M, section_top+6, 'Findings & verification actions', 16, BOLD, INK)
    if rows:
        p.right(R, section_top+12, 'Confidence = object detection', 8, REG, MUTED)
    _draw_findings_table(p, first_rows, section_top+30, BATCH_ROW_H)
    _draw_footer(p, needs_review, analysis, generated, f'{number:02d} / {total:02d}')
    c.showPage()

    # Extra pages when an image has more findings than fit under the photo
    for start in range(FIRST_PAGE_ROWS, len(rows), MORE_PAGE_ROWS):
        number += 1
        p = _Page(c)
        _draw_header(p, inspection_id, f"Image {item['image_number']:02d} (continued)", subtitle)
        p.text(M, 128, 'Findings & verification actions', 16, BOLD, INK)
        _draw_findings_table(p, rows[start:start+MORE_PAGE_ROWS], 152, BATCH_ROW_H, start+1)
        _draw_footer(p, needs_review, analysis, generated, f'{number:02d} / {total:02d}')
        c.showPage()
    return number
