"""Compact human-review panel: a clickable detection list plus a focused
Confirm / Reject / Undo control for whichever detection is selected.

Deliberately has no class or status filters, and no third "Pending"
button — Pending is simply the absence of a decision, and Undo returns a
reviewed detection to it.
"""
from __future__ import annotations

import streamlit as st

from components.layout import status_badge
from state.schemas import ReviewStatus
from state.session import (
    get_review_decision,
    get_selected_detection_index,
    set_review_note,
    set_review_status,
    set_selected_detection_index,
)


def render_detection_list(image_key: str, detections: list[dict]) -> int:
    """Render a compact clickable list; returns the active selected index."""
    selected = get_selected_detection_index(image_key)
    if selected is None or selected >= len(detections):
        selected = 0
        set_selected_detection_index(image_key, 0)

    if len(detections) == 1:
        return 0

    st.markdown('<div class="mg-muted" style="margin-bottom:6px;">Detections in this image</div>', unsafe_allow_html=True)
    for idx, det in enumerate(detections):
        decision = get_review_decision(image_key, idx)
        is_active = idx == selected
        cols = st.columns([5, 2])
        with cols[0]:
            label = f"{'●  ' if is_active else '　  '}{det['class_name'].title()} · {det['confidence'] * 100:.0f}%"
            if st.button(label, key=f"select_{image_key}_{idx}", width="stretch",
                         type="primary" if is_active else "secondary"):
                set_selected_detection_index(image_key, idx)
                st.rerun()
        with cols[1]:
            st.markdown(status_badge(decision["status"], status_key=decision["status"]), unsafe_allow_html=True)
    return selected


def render_review_controls(image_key: str, detections: list[dict], selected_index: int) -> None:
    if not detections:
        return
    det = detections[selected_index]
    decision = get_review_decision(image_key, selected_index)
    status = decision["status"]

    st.markdown(
        f'<div class="mg-muted">Detection</div>'
        f'<div style="font-size:18px;font-weight:600;color:var(--navy);margin-bottom:4px;">'
        f'{det["class_name"].title()}</div>',
        unsafe_allow_html=True,
    )
    st.markdown(status_badge(status, status_key=status), unsafe_allow_html=True)
    st.write("")

    if status == ReviewStatus.PENDING.value:
        cols = st.columns(2)
        with cols[0]:
            if st.button("Confirm", key=f"confirm_{image_key}_{selected_index}", type="primary", width="stretch"):
                set_review_status(image_key, selected_index, ReviewStatus.CONFIRMED.value)
                st.rerun()
        with cols[1]:
            if st.button("Reject", key=f"reject_{image_key}_{selected_index}", width="stretch"):
                set_review_status(image_key, selected_index, ReviewStatus.REJECTED.value)
                st.rerun()
    else:
        verb = "Confirmed" if status == ReviewStatus.CONFIRMED.value else "Rejected"
        st.markdown(f'<div class="mg-muted">Marked {verb.lower()}.</div>', unsafe_allow_html=True)
        if st.button("Undo", key=f"undo_{image_key}_{selected_index}", width="stretch"):
            set_review_status(image_key, selected_index, ReviewStatus.PENDING.value)
            st.rerun()

    with st.popover("Add note", width="stretch"):
        note = st.text_area(
            "Reviewer note", value=decision.get("note", ""),
            key=f"note_{image_key}_{selected_index}", height=90, label_visibility="collapsed",
            placeholder="Optional observation for this detection…",
        )
        if note != decision.get("note", ""):
            set_review_note(image_key, selected_index, note)
