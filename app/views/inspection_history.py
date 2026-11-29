"""Inspection History: retrieve, inspect, and resume saved inspections.

Composition follows MarineGuard_Design_Kit/preview.html's History
section (a real records table, not cards). Backed by the local SQLite
adapter in ``services.persistence`` — a replaceable local-preview
implementation, not the team's final shared persistence service (see
``docs/UI_INTEGRATION_CONTRACT.md``).
"""
from __future__ import annotations

import io

import streamlit as st
from PIL import Image

from components.image_viewer import draw_annotations
from components.layout import (
    render_body,
    render_caption,
    render_empty_state,
    render_notice,
    render_page_header,
    render_section_head,
    short_name,
    status_badge,
)
from state.navigation import go_to
from state.session import get_persistence_adapter, get_storage_mode, load_inspection_into_session

TABLE_COLS = [2.2, 1.6, 1, 1.8, 1.6, 1.6, 1]
TABLE_HEADERS = ["Inspection ID", "Date", "Images", "Confirmed findings", "Review status", "Report status", "Action"]


def render_inspection_history() -> None:
    open_id = st.session_state.get("history_open_id")
    if open_id:
        _render_detail(open_id)
    else:
        _render_list()


def _render_list() -> None:
    header_cols = st.columns([5, 1.3], vertical_alignment="bottom")
    with header_cols[0]:
        render_page_header("Workspace / Records", "Inspection history", "Retrieve saved inspections and resume your work.")
    with header_cols[1]:
        if st.button("New Inspection", type="primary"):
            go_to("inspection")

    if get_storage_mode() == "session":
        render_notice(
            "Inspection history is temporary and isolated to your current session. "
            "Download your reports before ending the session."
        )

    adapter = get_persistence_adapter()
    records = adapter.list_inspections()

    with st.container(border=True):
        render_section_head("Saved inspections", f"{len(records)} record(s)")

        if records:
            query = st.text_input(
                "Search", placeholder="Search by inspection ID or date…", label_visibility="collapsed",
            )
            if query:
                q = query.strip().lower()
                records = [r for r in records if q in r["id"].lower() or q in r["created_at"].lower()]

        if not records:
            render_empty_state("No inspections saved", "Complete or save an inspection to create your first record.")
            return

        # Header uses the same st.columns() spec as the data rows below so
        # the two stay pixel-aligned (a separate CSS grid drifts out of
        # sync with Streamlit's own column math as row width grows).
        with st.container(key="history_table_head"):
            head_cols = st.columns(TABLE_COLS)
            for col, label in zip(head_cols, TABLE_HEADERS):
                col.markdown(f"<span class='mg-table-head-cell'>{label}</span>", unsafe_allow_html=True)

        for item in records:
            with st.container(key=f"history_row_{item['id']}"):
                cols = st.columns(TABLE_COLS, vertical_alignment="center")
                cols[0].markdown(f"**{item['id']}**")
                cols[1].markdown(item["created_at"][:10])
                cols[2].markdown(str(item["images_processed"]))
                cols[3].markdown(f"Net {item['confirmed_net']} · Rope {item['confirmed_rope']}")
                cols[4].markdown(status_badge(item["status"], status_key=item["status"]), unsafe_allow_html=True)
                cols[5].markdown(status_badge(item["report_status"], status_key=item["report_status"]), unsafe_allow_html=True)
                with cols[6]:
                    if st.button("Open", key=f"open_{item['id']}"):
                        st.session_state["history_open_id"] = item["id"]
                        st.rerun()


def _render_detail(inspection_id: str) -> None:
    adapter = get_persistence_adapter()
    saved = adapter.load_inspection(inspection_id)

    header_cols = st.columns([5, 1.3], vertical_alignment="bottom")
    with header_cols[0]:
        render_page_header("Workspace / Records", inspection_id, "Saved inspection detail.")
    with header_cols[1]:
        if st.button("Back to list"):
            st.session_state.pop("history_open_id", None)
            st.rerun()

    if saved is None:
        render_empty_state("This inspection could not be found", "It may have been deleted.")
        return

    with st.container(border=True):
        top = st.columns(4)
        top[0].markdown(f"<span class='mg-muted'>Status</span><br/>{status_badge(saved.status, status_key=saved.status)}", unsafe_allow_html=True)
        top[1].markdown(f"<span class='mg-muted'>Report</span><br/>{status_badge(saved.report_status, status_key=saved.report_status)}", unsafe_allow_html=True)
        top[2].markdown(f"<span class='mg-muted'>Images</span><br/>{len(saved.images)}", unsafe_allow_html=True)
        top[3].markdown(f"<span class='mg-muted'>Last updated</span><br/>{saved.updated_at[:16].replace('T', ' ')}", unsafe_allow_html=True)

        st.write("")
        action_cols = st.columns([1, 1, 1, 3])
        with action_cols[0]:
            if st.button("Resume Review", type="primary"):
                load_inspection_into_session(saved)
                go_to("inspection")
        with action_cols[1]:
            if st.button("Open Report"):
                st.session_state["current_inspection_id"] = saved.id
                go_to("reports")
        with action_cols[2]:
            if st.button("Delete"):
                st.session_state["_confirm_delete"] = True
                st.rerun()

        if st.session_state.get("_confirm_delete"):
            st.markdown(
                '<div class="mg-notice">This permanently deletes the saved inspection, its images and its report. This cannot be undone.</div>',
                unsafe_allow_html=True,
            )
            confirm_cols = st.columns([1, 1, 4])
            with confirm_cols[0]:
                if st.button("Delete permanently", type="primary", key="confirm_delete_yes"):
                    adapter.delete_inspection(saved.id)
                    st.session_state.pop("_confirm_delete", None)
                    st.session_state.pop("history_open_id", None)
                    st.rerun()
            with confirm_cols[1]:
                if st.button("Cancel", key="confirm_delete_no"):
                    st.session_state.pop("_confirm_delete", None)
                    st.rerun()

    render_section_head("Images")
    for image in saved.images:
        with st.container(border=True):
            net = sum(1 for d in image.detections if d["class_name"].lower() == "net")
            rope = sum(1 for d in image.detections if d["class_name"].lower() == "rope")
            render_body(
                f"<strong title='{image.name}'>{short_name(image.name)}</strong> &middot; "
                f"{image.width}×{image.height} px &middot; Net {net} &middot; Rope {rope}"
            )
            cols = st.columns(2)
            original = Image.open(io.BytesIO(image.original_png))
            with cols[0]:
                render_caption("Original")
                st.image(original, width="stretch")
            with cols[1]:
                render_caption("AI annotated (predicted boxes, as reviewed below)")
                annotated = draw_annotations(original, image.detections) if image.detections else original
                st.image(annotated, width="stretch")

            if image.detections:
                for det in image.detections:
                    row = st.columns([3, 2, 3])
                    row[0].markdown(det["class_name"].title())
                    row[1].markdown(f"<span class='mg-muted'>{det['confidence'] * 100:.0f}%</span>", unsafe_allow_html=True)
                    row[2].markdown(status_badge(det["status"], status_key=det["status"]), unsafe_allow_html=True)
            elif image.inspection_complete:
                render_caption("Reviewed — no gear found.")
            else:
                render_caption("No candidate detections.")
