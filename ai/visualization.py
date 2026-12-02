
import cv2
from PIL import Image, ImageDraw, ImageFont
from collections import Counter


STATUS_COLORS = {
    "Potentially Blocked": (0, 0, 255),
    "Requires Review": (0, 165, 255),
    "No Obstruction Detected": (0, 180, 0)
}


# Draw a bounding box
def draw_box(image, obj, color, thickness=3):

    x1 = int(obj["bbox_x"])
    y1 = int(obj["bbox_y"])

    x2 = int(obj["bbox_x"] + obj["bbox_width"])
    y2 = int(obj["bbox_y"] + obj["bbox_height"])

    cv2.rectangle(
        image,
        (x1, y1),
        (x2, y2),
        color,
        thickness
    )


# Refined spatial visualization
def visualize_spatial_refined(image_path, data):

    image = cv2.imread(str(image_path))

    if image is None:
        raise ValueError("Unable to read image")

    height, width = image.shape[:2]

    scale = max(
        0.35,
        min(width, height) / 1000 * 0.65
    )

    thickness = max(
        1,
        int(min(width, height) / 400)
    )

    overlay = image.copy()

    # Draw transparent access regions
    for obj in data["safety_analysis"]:

        region = obj["access_region"]
        color = STATUS_COLORS[obj["status"]]

        if region is not None:
            draw_box(overlay, region, color, -1)

    image = cv2.addWeighted(
        overlay, 0.15,
        image, 0.85,
        0
    )

    # Draw safety objects and labels
    for obj in data["safety_analysis"]:

        color = STATUS_COLORS[obj["status"]]
        region = obj["access_region"]

        if region is not None:
            draw_box(
                image, region, color, thickness
            )

        draw_box(
            image, obj, color, thickness + 1
        )

        label = obj["detected_class"].replace("_", " ")

        x = int(obj["bbox_x"])
        y = int(obj["bbox_y"])

        (text_width, text_height), baseline = cv2.getTextSize(
            label,
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            thickness
        )

        x = max(
            0,
            min(x, width - text_width - 6)
        )

        y = max(
            text_height + 8,
            min(y, height - baseline - 4)
        )

        cv2.rectangle(
            image,
            (x, y - text_height - 6),
            (x + text_width + 6, y + baseline),
            color,
            -1
        )

        cv2.putText(
            image,
            label,
            (x + 3, y - 3),
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            (255, 255, 255),
            thickness,
            cv2.LINE_AA
        )

    return Image.fromarray(
        cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    )


# Add the inspection summary panel
def add_inspection_summary(annotated_image, data):

    width, height = annotated_image.size

    status = data["overall_status"]

    colors = {
        "Potentially Blocked": "#DC2626",
        "Requires Review": "#D97706",
        "No Obstruction Detected": "#16A34A"
    }

    status_color = colors[status]

    counts = Counter(
        obj["status"]
        for obj in data["safety_analysis"]
    )

    canvas_width = max(width, 750)

    font_size = max(
        16, int(canvas_width * 0.018)
    )

    line_height = int(font_size * 1.8)
    padding = int(font_size * 0.8)

    try:

        font = ImageFont.truetype(
            "DejaVuSans.ttf", font_size
        )

        bold_font = ImageFont.truetype(
            "DejaVuSans-Bold.ttf", font_size
        )

    except OSError:

        font = ImageFont.load_default(
            size=font_size
        )

        bold_font = ImageFont.load_default(
            size=font_size
        )

    lines = [
        f"Safety objects: {len(data['safety_analysis'])}",
        f"Potentially Blocked: {counts['Potentially Blocked']}",
        f"Requires Review: {counts['Requires Review']}",
        f"No Obstruction Detected: {counts['No Obstruction Detected']}",
        f"Manual review: {'Yes' if data['requires_manual_review'] else 'No'}"
    ]

    for alert in data["review_alerts"]:

        lines.append(
            f"Alert: {alert['alert_type']}"
        )

    panel_height = (
        (len(lines) + 2) * line_height
        + padding * 2
    )

    canvas = Image.new(
        "RGB",
        (canvas_width, height + panel_height),
        "white"
    )

    canvas.paste(
        annotated_image,
        ((canvas_width - width) // 2, 0)
    )

    draw = ImageDraw.Draw(canvas)

    draw.rectangle(
        (
            0,
            height,
            canvas_width,
            height + line_height * 2
        ),
        fill=status_color
    )

    draw.text(
        (padding, height + padding),
        f"RASD | {status}",
        font=bold_font,
        fill="white"
    )

    y = height + line_height * 2 + padding

    for line in lines:

        draw.text(
            (padding, y),
            line,
            font=font,
            fill="#222222"
        )

        y += line_height

    return canvas
