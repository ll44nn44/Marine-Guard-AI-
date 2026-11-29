"""Image-first viewer for the Inspection results workspace.

Draws its own annotation overlay from the raw ``box_xyxy`` prediction
coordinates (never mutating them) so the selected detection can be
highlighted distinctly from the rest — something the model's own
``result.plot()`` output cannot do per-detection.
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from state.session import normalize_class_name

NET_COLOR = (184, 132, 46)     # CLASS_NET
ROPE_COLOR = (28, 127, 160)    # CLASS_ROPE
HIGHLIGHT_COLOR = (22, 59, 82)  # Atlantic Blue


def _class_color(class_name: str) -> tuple[int, int, int]:
    return NET_COLOR if normalize_class_name(class_name) == "net" else ROPE_COLOR


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.truetype("arial.ttf", size)
    except Exception:
        return ImageFont.load_default()


def draw_annotations(image: Image.Image, detections: list[dict], selected_index: int | None = None) -> Image.Image:
    """Return a new annotated copy of ``image``; the input is untouched."""
    canvas = image.convert("RGB").copy()
    draw = ImageDraw.Draw(canvas)
    scale = max(1, round(min(canvas.width, canvas.height) / 480))
    font = _font(13 * scale)

    for idx, det in enumerate(detections):
        x1, y1, x2, y2 = det["box_xyxy"]
        color = _class_color(det["class_name"])
        is_selected = idx == selected_index
        width = (4 if is_selected else 2) * scale
        if is_selected:
            draw.rectangle([x1 - 2, y1 - 2, x2 + 2, y2 + 2], outline=HIGHLIGHT_COLOR, width=width + 2 * scale)
        draw.rectangle([x1, y1, x2, y2], outline=color, width=width)

        label = f"{det['class_name'].title()} {det['confidence'] * 100:.0f}%"
        text_bbox = draw.textbbox((0, 0), label, font=font)
        text_w, text_h = text_bbox[2] - text_bbox[0], text_bbox[3] - text_bbox[1]
        pad = 3 * scale
        label_y = y1 - text_h - 2 * pad if y1 - text_h - 2 * pad > 0 else y1
        draw.rectangle([x1, label_y, x1 + text_w + 2 * pad, label_y + text_h + 2 * pad], fill=color)
        draw.text((x1 + pad, label_y + pad // 2), label, fill=(255, 255, 255), font=font)

    return canvas
