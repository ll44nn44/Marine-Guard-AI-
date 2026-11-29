"""Professional PDF inspection report generation.

No team-owned PDF generator was found anywhere in the supplied project
(see ``docs/UI_INTEGRATION_CONTRACT.md``), so this is an isolated
UI-layer implementation using ReportLab (new dependency — see
``requirements.txt`` and ``docs/UI_IMPLEMENTATION_MANIFEST.md``), kept
behind a narrow function the team can replace later.

Builds a real, structured A4 document from embedded text and images —
never a screenshot of the application.
"""
from __future__ import annotations

import io

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ATLANTIC = colors.HexColor("#163B52")
MARINE = colors.HexColor("#286A89")
SLATE = colors.HexColor("#607784")
BORDER = colors.HexColor("#D7E1E6")
CONFIRMED = colors.HexColor("#287B63")
REJECTED = colors.HexColor("#B64F51")
PENDING = colors.HexColor("#96723B")


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("MGTitle", fontSize=22, leading=26, textColor=ATLANTIC, fontName="Helvetica-Bold", spaceAfter=2))
    styles.add(ParagraphStyle("MGSubtitle", fontSize=11, leading=14, textColor=SLATE, spaceAfter=14))
    styles.add(ParagraphStyle("MGSection", fontSize=13, leading=16, textColor=ATLANTIC, fontName="Helvetica-Bold", spaceBefore=16, spaceAfter=6))
    styles.add(ParagraphStyle("MGBody", fontSize=10, leading=15, textColor=colors.HexColor("#203E49")))
    styles.add(ParagraphStyle("MGCaption", fontSize=8.5, leading=11, textColor=SLATE))
    styles.add(ParagraphStyle("MGBrand", fontSize=10.5, leading=13, textColor=MARINE, fontName="Helvetica-Bold", spaceAfter=10))
    return styles


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(SLATE)
    canvas.drawString(20 * mm, 12 * mm, "MarineGuard AI — research prototype. Every finding requires human verification.")
    canvas.drawRightString(190 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _status_color(status: str):
    return {"Confirmed": CONFIRMED, "Rejected": REJECTED, "Pending": PENDING}.get(status, PENDING)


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
    """Return a complete PDF document as bytes.

    ``images`` is a list of dicts with keys: ``name``, ``original_png``,
    ``annotated_png`` (both PNG bytes), and ``detections`` (list of dicts
    with ``class_name``, ``confidence``, ``status``).
    """
    styles = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        topMargin=20 * mm, bottomMargin=20 * mm, leftMargin=20 * mm, rightMargin=20 * mm,
        title=f"MarineGuard AI Inspection Report {inspection_id}",
    )
    story = []

    # --- Header -----------------------------------------------------
    story.append(Paragraph("MARINEGUARD AI", styles["MGBrand"]))
    story.append(Paragraph("Inspection Report", styles["MGTitle"]))
    story.append(Paragraph("AI-assisted underwater fishing-gear inspection — human-verified findings", styles["MGSubtitle"]))

    meta_table = Table(
        [
            ["Inspection ID", inspection_id, "Date", inspection_date],
            ["Report status", report_status, "Images processed", str(images_processed)],
        ],
        colWidths=[32 * mm, 48 * mm, 32 * mm, 48 * mm],
    )
    meta_table.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 9),
        ("FONT", (2, 0), (2, -1), "Helvetica-Bold", 9),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#203E49")),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F7F6F2")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F7F6F2")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_table)

    # --- Verified findings -------------------------------------------
    story.append(Paragraph("Verified Findings", styles["MGSection"]))
    findings_table = Table(
        [
            ["Confirmed Net", "Confirmed Rope", "Rejected", "Pending", "Reviews complete"],
            [str(confirmed_net), str(confirmed_rope), str(rejected_candidates), str(pending_candidates),
             f"{images_reviewed_complete}/{images_processed}"],
        ],
        colWidths=[26 * mm] * 4 + [36 * mm],
    )
    findings_table.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
        ("FONT", (0, 1), (-1, 1), "Helvetica-Bold", 14),
        ("TEXTCOLOR", (0, 0), (-1, 0), SLATE),
        ("TEXTCOLOR", (0, 1), (-1, 1), ATLANTIC),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(findings_table)
    story.append(Paragraph(
        "Confirmed counts include only candidate detections a human reviewer explicitly "
        "confirmed. Pending candidates are not counted as verified findings.",
        styles["MGCaption"],
    ))

    # --- Narrative -----------------------------------------------------
    story.append(Paragraph("Findings Narrative", styles["MGSection"]))
    if narrative_text:
        story.append(Paragraph(f"<i>Source: {narrative_source}</i>", styles["MGCaption"]))
        story.append(Spacer(1, 4))
        for para in narrative_text.split("\n\n"):
            clean = para.replace("\n", "<br/>").strip()
            if clean:
                story.append(Paragraph(clean, styles["MGBody"]))
                story.append(Spacer(1, 4))
    else:
        story.append(Paragraph("Narrative reporting is awaiting integration.", styles["MGBody"]))

    if model_limitations:
        story.append(Paragraph("Limitations", styles["MGSection"]))
        for item in model_limitations:
            story.append(Paragraph(f"&bull; {item}", styles["MGBody"]))

    # --- Visual evidence -------------------------------------------------
    if images:
        story.append(PageBreak())
        story.append(Paragraph("Visual Evidence", styles["MGSection"]))
        for img in images:
            story.append(Paragraph(img["name"], styles["MGBody"]))
            orig = PILImage.open(io.BytesIO(img["original_png"]))
            annot = PILImage.open(io.BytesIO(img["annotated_png"]))
            cell_w = 78 * mm
            orig_h = cell_w * orig.height / orig.width
            annot_h = cell_w * annot.height / annot.width
            row = [
                [RLImage(io.BytesIO(img["original_png"]), width=cell_w, height=orig_h),
                 RLImage(io.BytesIO(img["annotated_png"]), width=cell_w, height=annot_h)],
                [Paragraph("Original", styles["MGCaption"]), Paragraph("AI annotated (unreviewed boxes shown as predicted)", styles["MGCaption"])],
            ]
            evidence_table = Table(row, colWidths=[cell_w + 4, cell_w + 4])
            evidence_table.setStyle(TableStyle([
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 4),
            ]))
            story.append(evidence_table)

            det_rows = [["Class", "Confidence", "Status"]]
            for det in img.get("detections", []):
                det_rows.append([det["class_name"].title(), f"{det['confidence'] * 100:.0f}%", det["status"]])
            if len(det_rows) > 1:
                det_table = Table(det_rows, colWidths=[50 * mm, 35 * mm, 35 * mm])
                style_cmds = [
                    ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
                    ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
                    ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
                for row_idx, det in enumerate(img.get("detections", []), start=1):
                    style_cmds.append(("TEXTCOLOR", (2, row_idx), (2, row_idx), _status_color(det["status"])))
                det_table.setStyle(TableStyle(style_cmds))
                story.append(Spacer(1, 4))
                story.append(det_table)
            else:
                story.append(Paragraph("No candidate detections in this image.", styles["MGCaption"]))
            story.append(Spacer(1, 12))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
