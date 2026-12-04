"""Render approved inspection data as a paginated, in-memory A4 PDF."""
from __future__ import annotations

import io
import math
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage, KeepTogether, Paragraph, SimpleDocTemplate, Table, TableStyle

ATLANTIC = colors.HexColor("#163B52")
MARINE = colors.HexColor("#286A89")
SLATE = colors.HexColor("#526875")
BORDER = colors.HexColor("#D7E1E6")
PALE = colors.HexColor("#EEF5F7")
INK = colors.HexColor("#203E49")
WIDTH = A4[0] - 32 * mm - 12  # default frame padding on both sides


def _styles():
    body = ParagraphStyle("MGBody", fontName="Helvetica", fontSize=10, leading=13, textColor=INK, spaceAfter=3, allowOrphans=0, allowWidows=0)
    return {
        "body": body,
        "title": ParagraphStyle("MGTitle", parent=body, fontName="Helvetica-Bold", fontSize=25, leading=30, textColor=ATLANTIC, spaceAfter=3, keepWithNext=1),
        "brand": ParagraphStyle("MGBrand", parent=body, fontName="Helvetica-Bold", fontSize=10, textColor=MARINE, spaceAfter=3, keepWithNext=1),
        "section": ParagraphStyle("MGSection", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=ATLANTIC, spaceBefore=8, spaceAfter=4, keepWithNext=1),
        "caption": ParagraphStyle("MGCaption", parent=body, fontSize=8.5, leading=11, textColor=SLATE, spaceAfter=3),
        "label": ParagraphStyle("MGLabel", parent=body, fontName="Helvetica-Bold", fontSize=9, leading=12, spaceAfter=0),
        "cell": ParagraphStyle("MGCell", parent=body, fontSize=9, leading=12, spaceAfter=0),
        "head": ParagraphStyle("MGHead", parent=body, fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=colors.white, spaceAfter=0),
        "image": ParagraphStyle("MGImage", parent=body, fontName="Helvetica-Bold", textColor=MARINE, spaceBefore=7, spaceAfter=4, keepWithNext=1),
    }


def _p(value, style):
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(MARINE)
    canvas.setLineWidth(1.5)
    canvas.line(16 * mm, A4[1] - 10 * mm, A4[0] - 16 * mm, A4[1] - 10 * mm)
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(16 * mm, 13 * mm, A4[0] - 16 * mm, 13 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(SLATE)
    canvas.drawString(16 * mm, 8.5 * mm, "MarineGuard AI | Research prototype")
    canvas.drawRightString(A4[0] - 16 * mm, 8.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _table(rows, fractions, header=True):
    table = Table(rows, colWidths=[WIDTH * f for f in fractions], repeatRows=int(header), hAlign="LEFT", splitByRow=1)
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, BORDER),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), ATLANTIC), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE])]
    else:
        commands += [("ROWBACKGROUNDS", (0, 0), (-1, -1), [PALE, colors.white])]
    table.setStyle(TableStyle(commands))
    return table


def _report_parts(text, source, facts, limitations):
    """Hide only exact generated duplicates; keep edited facts and free text.

    The two existing reporting adapters embed authoritative facts in their
    editable text. Unknown/custom sources are left intact.
    """
    unique_limits = list(dict.fromkeys(str(x) for x in limitations))
    narrative, model = [], []
    if not text:
        return narrative, model, unique_limits
    generated = source.startswith(("Gemini AI narrative", "Structured summary"))
    if not generated:
        return [text], model, unique_limits
    duplicate_lines = {
        "MARINEGUARD AI — INSPECTION REPORT", "STRUCTURED INSPECTION SUMMARY (not AI-generated)",
        "HUMAN-CONFIRMED FINDINGS", "Human-confirmed candidate detections:", "REVIEW STATUS",
        "AI-GENERATED NARRATIVE (review before approving report)",
        *facts,
    }
    section = "narrative"
    for raw in text.splitlines():
        line = raw.strip()
        if line in ("MODEL IDENTIFICATION", "Model identification:"):
            section = "model"
            continue
        if line in ("MODEL LIMITATIONS", "Model limitations to disclose alongside this summary:"):
            section = "limits"
            continue
        if line == "Reviewer notes:":
            section = "narrative"
        if not line:
            if section == "narrative":
                narrative.append("")
            section = "narrative"
            continue
        if line in duplicate_lines:
            section = "narrative"
            continue
        item = line[2:] if line.startswith("- ") else line
        if item in unique_limits:
            continue
        if section == "model":
            model.append(item)
        elif section == "limits":
            unique_limits.append(item)
        else:
            narrative.append(raw)
    return [p.strip() for p in "\n".join(narrative).split("\n\n") if p.strip()], list(dict.fromkeys(model)), unique_limits


def _fit_image(data):
    with PILImage.open(io.BytesIO(data)) as image:
        w, h = image.size
    scale = min((WIDTH / 2 - 16) / w, (62 * mm) / h)
    return RLImage(io.BytesIO(data), width=w * scale, height=h * scale)


def _confidence(value):
    if value is None:
        return "Not available"
    try:
        score = float(value)
        if math.isfinite(score) and 0 <= score <= 1:
            return f"{score * 100:.0f}%"
    except (ValueError, TypeError):
        pass
    return "Not available"


def generate_inspection_pdf(
    inspection_id: str,
    inspection_date: str,
    images_processed: int,
    images_reviewed_complete: int,
    confirmed_net: int,
    confirmed_rope: int,
    rejected_candidates: int,
    pending_candidates: int,
    report_status: str,
    narrative_text: str | None,
    narrative_source: str,
    images: list[dict],
    model_limitations: list[str],
) -> bytes:
    """Return PDF bytes using the existing report payload and image dictionaries."""
    s = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=14 * mm, bottomMargin=17 * mm, leftMargin=16 * mm, rightMargin=16 * mm, title=f"MarineGuard AI Inspection Report {inspection_id}")
    p = lambda value, key="body": _p(value, s[key])
    story = [p("MARINEGUARD AI", "brand"), p("Marine inspection report", "title"), p("AI-assisted underwater fishing-gear inspection", "caption")]
    story.append(_table([
        [p("Inspection ID", "label"), p(inspection_id, "cell"), p("Date", "label"), p(inspection_date, "cell")],
        [p("Report status", "label"), p(report_status, "cell"), p("Reviewed / processed", "label"), p(f"{images_reviewed_complete} / {images_processed}", "cell")],
    ], [.19, .32, .22, .27], header=False))
    story += [p("01  Inspection overview", "section"), p("Report approval and detection verification are separate decisions. The findings below reflect the recorded human review.")]
    story += [p("02  Human-verified findings", "section"), _table([
        [p(x, "head") for x in ("Confirmed nets", "Confirmed ropes", "Total confirmed", "Rejected", "Pending")],
        [p(x, "label") for x in (confirmed_net, confirmed_rope, confirmed_net + confirmed_rope, rejected_candidates, pending_candidates)],
    ], [.22, .22, .22, .17, .17]), p("Only confirmed candidates are verified findings; rejected and pending candidates are excluded.", "caption")]
    facts = {
        f"Inspection ID: {inspection_id}", f"Inspection date: {inspection_date}",
        f"Images processed: {images_processed}", f"Images with completed review: {images_reviewed_complete}",
        f"Images with a completed review: {images_reviewed_complete}",
        f"Total confirmed: {confirmed_net + confirmed_rope}", f"Net: {confirmed_net}", f"- Net: {confirmed_net}", f"Rope: {confirmed_rope}", f"- Rope: {confirmed_rope}",
        f"Rejected candidates: {rejected_candidates}", f"Rejected candidate detections: {rejected_candidates}",
        f"Pending (unreviewed) candidates: {pending_candidates}", f"Pending (unreviewed) candidate detections: {pending_candidates}",
    }
    paragraphs, model, limits = _report_parts(narrative_text, narrative_source or "", facts, model_limitations)
    story.append(p("03  Gemini AI narrative" if (narrative_source or "").startswith("Gemini AI narrative") else "03  Narrative summary", "section"))
    if narrative_source:
        story.append(p(f"Source: {narrative_source}", "caption"))
    story.extend(p(x) for x in (paragraphs or ["No additional narrative text provided."]))
    story.append(p("04  Model identification and limitations", "section"))
    if model:
        story.extend(p(x) for x in model)
    else:
        story.append(p("Model identification not specified in the report text.", "caption"))
    story.extend(p(f"• {x}") for x in limits)
    for idx, img in enumerate(images, 1):
        name = f"Image {idx}: {img['name']}"
        pair = Table([
            [p("Original underwater image", "label"), p("YOLO-annotated image", "label")],
            [_fit_image(img["original_png"]), _fit_image(img["annotated_png"])],
        ], colWidths=[WIDTH / 2] * 2, hAlign="LEFT")
        pair.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PALE), ("BOX", (0, 0), (-1, -1), .5, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), .5, BORDER), ("ALIGN", (0, 1), (-1, 1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        detections = img.get("detections", [])
        block = ([p("05  Visual evidence", "section")] if idx == 1 else []) + [p(name, "image"), pair, p("Boxes show model predictions; review decisions are listed below.", "caption")]
        if detections:
            rows = [[p("Candidate / class", "head"), p("Confidence", "head"), p("Review decision", "head")]]
            for n, det in enumerate(detections, 1):
                rows.append([p(f"{n}. {str(det.get('class_name', 'Not available')).title()}", "cell"), p(_confidence(det.get("confidence")), "cell"), p(det.get("status") or "Not available", "cell")])
            table = _table(rows, [.44, .25, .31])
            # Repeat the image identifier on continuation pages for long tables.
            if len(detections) > 10:
                rows.insert(0, [p(name, "head"), "", ""])
                table = _table(rows, [.44, .25, .31])
                table.repeatRows = 2
                table.setStyle(TableStyle([("SPAN", (0, 0), (-1, 0)), ("BACKGROUND", (0, 1), (-1, 1), ATLANTIC)]))
                story.append(KeepTogether(block))
                story.append(table)
                continue
            block.append(table)
        else:
            block.append(p("No candidate detections in this image.", "caption"))
        story.append(KeepTogether(block))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
