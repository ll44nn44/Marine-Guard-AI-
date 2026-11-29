"""Reports: a professional document review and approval workspace.

Composition follows MarineGuard_Design_Kit/preview.html's Reports
section (a white "paper" document with a navy top rule, numbered
sections, plus an adjacent actions panel). Always reads and writes
through ``services.persistence`` once an inspection has been saved, so
an approved report is restart-durable and always reflects the
inspection's current saved state — not a stale in-memory snapshot.
"""
from __future__ import annotations

import hashlib
import html
import io
import json

import streamlit as st
from PIL import Image

from components.image_viewer import draw_annotations
from components.layout import (
    render_caption,
    render_empty_state,
    render_eyebrow,
    render_metrics,
    render_notice,
    render_page_header,
    render_rule,
    render_section_head,
    short_name,
    status_badge,
)
from services.export_service import build_report_payload, review_records_to_csv
from services.pdf_export import generate_inspection_pdf
from services.reporting_adapter import generate_narrative, generate_structured_summary, narrative_provider_available
from state.navigation import go_to
from state.schemas import ReportStatus, ReviewStatus
from state.session import get_current_inspection_id, get_persistence_adapter, get_processed_images, is_dirty, save_current_inspection

MODEL_LIMITATIONS = [
    "Trained primarily on Bistrina-area imagery; not validated for all underwater locations.",
    "Confidence reflects the model's own score, not measured accuracy.",
    "Every finding requires human verification before being treated as confirmed.",
]


def _records_from_saved(saved) -> list[dict]:
    records = []
    for img in saved.images:
        for idx, det in enumerate(img.detections):
            records.append({
                "image_key": img.image_key, "image_name": img.name, "detection_index": idx,
                "class_id": det["class_id"], "class_name": det["class_name"], "confidence": det["confidence"],
                "box_xyxy": det["box_xyxy"], "status": det.get("status", ReviewStatus.PENDING.value),
                "reviewer_note": det.get("note", ""), "updated_at": "",
            })
    return records


def _reviewed_complete_count(saved) -> int:
    count = 0
    for img in saved.images:
        if not img.detections:
            if img.inspection_complete:
                count += 1
            continue
        if all(d.get("status", ReviewStatus.PENDING.value) != ReviewStatus.PENDING.value for d in img.detections):
            count += 1
    return count


def _snapshot_hash(saved, narrative_text: str) -> str:
    material = json.dumps([[d["class_name"], d.get("status")] for img in saved.images for d in img.detections]) + "||" + (narrative_text or "")
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def render_reports() -> None:
    adapter = get_persistence_adapter()
    records = adapter.list_inspections()
    current_id = get_current_inspection_id()

    header_cols = st.columns([5, 1.6], vertical_alignment="bottom")
    with header_cols[0]:
        render_page_header("Workspace / Reports", "Inspection report", "Review verified findings and prepare a document for approval.")

    if not records and current_id is None:
        with header_cols[1]:
            st.markdown(status_badge("Not Created"), unsafe_allow_html=True)
        if get_processed_images():
            render_empty_state("Save your inspection to create its report.")
            if st.button("Save Inspection", type="primary"):
                save_current_inspection()
                st.rerun()
        else:
            render_empty_state("No inspection selected", "Complete an inspection to create a report.")
            if st.button("Go to Inspection"):
                go_to("inspection")
        return

    ids = [r["id"] for r in records]
    if current_id and current_id not in ids:
        ids = [current_id] + ids
    default_index = ids.index(current_id) if current_id in ids else 0
    if len(ids) > 1:
        selected_id = st.selectbox("Inspection", ids, index=default_index, label_visibility="collapsed")
    else:
        selected_id = ids[0]

    saved = adapter.load_inspection(selected_id)
    if saved is None:
        render_empty_state("This inspection has not been saved yet", "Save it from the Inspection workspace first.")
        return

    with header_cols[1]:
        st.markdown(status_badge(saved.report_status, status_key=saved.report_status), unsafe_allow_html=True)

    if selected_id == current_id and is_dirty():
        render_caption("This inspection has unsaved review changes. Save it in Inspection to include them here.")

    records_flat = _records_from_saved(saved)
    reviewed_complete = _reviewed_complete_count(saved)
    payload = build_report_payload(
        inspection_id=saved.id,
        inspection_date=saved.created_at[:10],
        images_processed=len(saved.images),
        images_reviewed_complete=reviewed_complete,
        review_records=records_flat,
        model_identification={"checkpoint": "models/best.pt (original YOLO26n)", "classes": "Net, Rope"},
        model_limitations=MODEL_LIMITATIONS,
    )

    # Approval invalidation: recompute hash against stored state
    if saved.report_status == ReportStatus.APPROVED.value:
        live_hash = _snapshot_hash(saved, saved.report_text or "")
        if live_hash != (saved.report_snapshot_hash or ""):
            adapter.update_report(saved.id, saved.report_text or "", saved.report_source or "", ReportStatus.DRAFT.value, live_hash)
            saved = adapter.load_inspection(selected_id)
            st.warning("The underlying inspection data changed since approval. This report has been returned to Draft.")

    doc_col, control_col = st.columns([2.1, 1], gap="medium")

    with doc_col, st.container(key="report_paper"):
        render_eyebrow("MarineGuard AI")
        st.markdown("<h2>Marine Inspection Report</h2>", unsafe_allow_html=True)
        st.markdown(f"<p class='mg-muted'>{saved.id} &middot; {saved.created_at[:10]}</p>", unsafe_allow_html=True)
        render_rule()

        st.markdown("<h3>01 &middot; Inspection summary</h3>", unsafe_allow_html=True)
        render_metrics(
            [
                ("Images", payload.images_processed),
                ("Confirmed nets", payload.confirmed_net),
                ("Confirmed ropes", payload.confirmed_rope),
            ],
            paper=True,
        )

        st.markdown("<h3>02 &middot; Narrative findings</h3>", unsafe_allow_html=True)
        if saved.report_text:
            render_caption(f"Source: {saved.report_source}")
            st.markdown(f"<p class='mg-body'>{html.escape(saved.report_text).replace(chr(10), '<br/>')}</p>", unsafe_allow_html=True)
        else:
            render_notice("Report content will appear after a summary is generated and, where connected, the reporting service is available.")

        render_rule()
        st.markdown("<h3>03 &middot; Visual evidence</h3>", unsafe_allow_html=True)
        for img in saved.images:
            original = Image.open(io.BytesIO(img.original_png))
            annotated = draw_annotations(original, img.detections) if img.detections else original
            st.markdown(f"<p class='mg-body'><strong title='{img.name}'>{short_name(img.name)}</strong></p>", unsafe_allow_html=True)
            evidence_cols = st.columns(2)
            with evidence_cols[0]:
                st.image(original, width="stretch", caption="Original")
            with evidence_cols[1]:
                caption = "AI annotated" if img.detections else "No candidates detected"
                st.image(annotated, width="stretch", caption=caption)
            for det in img.detections:
                st.markdown(
                    f'{det["class_name"].title()} &middot; {det["confidence"] * 100:.0f}% &middot; '
                    f'{status_badge(det["status"], status_key=det["status"])}',
                    unsafe_allow_html=True,
                )

    with control_col, st.container(border=True):
        st.markdown("<h2>Report actions</h2>", unsafe_allow_html=True)

        if not narrative_provider_available():
            render_notice("Gemini narrative is unavailable until GEMINI_API_KEY is configured. Structured summaries still work.")
        else:
            if st.button("Generate AI Narrative", width="stretch"):
                try:
                    text = generate_narrative(payload)
                except (RuntimeError, ValueError):
                    st.warning("Gemini could not generate a narrative. You can still use Generate Summary below.")
                else:
                    new_hash = _snapshot_hash(saved, text)
                    adapter.update_report(saved.id, text, "Gemini AI narrative (human review required)", ReportStatus.DRAFT.value, new_hash)
                    st.rerun()

        if st.button("Generate Summary", width="stretch"):
            text = generate_structured_summary(payload)
            new_hash = _snapshot_hash(saved, text)
            adapter.update_report(saved.id, text, "Structured summary (not AI-generated)", ReportStatus.DRAFT.value, new_hash)
            st.rerun()

        if saved.report_text:
            edited = st.text_area("Edit report", value=saved.report_text, height=180, label_visibility="collapsed")
            if edited != saved.report_text:
                new_hash = _snapshot_hash(saved, edited)
                adapter.update_report(saved.id, edited, saved.report_source or "", ReportStatus.DRAFT.value, new_hash)
                st.rerun()

            render_rule()
            if saved.report_status == ReportStatus.DRAFT.value:
                if payload.pending_candidates:
                    render_caption(f"{payload.pending_candidates} candidate detection(s) are still Pending review.")
                if st.button("Approve Report", type="primary", width="stretch"):
                    approved_hash = _snapshot_hash(saved, saved.report_text or "")
                    adapter.update_report(saved.id, saved.report_text or "", saved.report_source or "", ReportStatus.APPROVED.value, approved_hash)
                    st.rerun()
            elif saved.report_status == ReportStatus.APPROVED.value:
                render_caption("Approved. Editing the text above will return it to Draft.")

            st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
            if saved.report_status == ReportStatus.APPROVED.value:
                pdf_bytes = generate_inspection_pdf(
                    inspection_id=saved.id, inspection_date=saved.created_at[:10],
                    images_processed=payload.images_processed, images_reviewed_complete=payload.images_reviewed_complete,
                    confirmed_net=payload.confirmed_net, confirmed_rope=payload.confirmed_rope,
                    rejected_candidates=payload.rejected_candidates, pending_candidates=payload.pending_candidates,
                    report_status=saved.report_status, narrative_text=saved.report_text, narrative_source=saved.report_source or "",
                    images=[{"name": img.name, "original_png": img.original_png, "annotated_png": img.annotated_png, "detections": img.detections} for img in saved.images],
                    model_limitations=MODEL_LIMITATIONS,
                )
                st.download_button("Download PDF", data=pdf_bytes, file_name=f"{saved.id}_report.pdf", mime="application/pdf",
                                    type="primary", width="stretch")
            else:
                st.button("Download PDF", disabled=True, width="stretch")
                render_caption("PDF export becomes available after approval.")

        render_rule()
        with st.popover("More exports", width="stretch"):
            st.download_button("Detection records (CSV)", data=review_records_to_csv(records_flat),
                                file_name=f"{saved.id}_records.csv", mime="text/csv", width="stretch")
            st.download_button("Structured data (JSON)", data=json.dumps(payload.to_dict(), indent=2),
                                file_name=f"{saved.id}_data.json", mime="application/json", width="stretch")
