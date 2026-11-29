"""Responsive thumbnail galleries used in the Inspection workspace: a
pre-analysis upload preview, and a processed-image selector for the
results stage.
"""
from __future__ import annotations

import streamlit as st

from components.layout import status_badge


def render_upload_gallery(entries: list[dict]) -> None:
    """``entries``: [{"name": str, "thumbnail": PIL.Image|None, "valid": bool, "error": str|None}]."""
    if not entries:
        return
    cols_per_row = 4
    for row_start in range(0, len(entries), cols_per_row):
        row = entries[row_start:row_start + cols_per_row]
        cols = st.columns(cols_per_row)
        for col, entry in zip(cols, row):
            with col:
                if entry["thumbnail"] is not None:
                    st.image(entry["thumbnail"], width="stretch")
                short_name = entry["name"] if len(entry["name"]) <= 22 else entry["name"][:19] + "…"
                st.markdown(f'<div class="mg-muted" title="{entry["name"]}">{short_name}</div>', unsafe_allow_html=True)
                if entry["valid"]:
                    st.markdown(status_badge("Ready", status_key="Approved"), unsafe_allow_html=True)
                else:
                    st.markdown(status_badge(entry.get("error") or "Invalid", status_key="Error"), unsafe_allow_html=True)


def render_processed_gallery(items: list[dict], selected_key: str | None) -> str | None:
    """``items``: [{"image_key", "name", "thumbnail", "net", "rope"}].

    Renders a compact clickable thumbnail strip; returns the key clicked
    this run, or None if no click happened.
    """
    clicked: str | None = None
    cols = st.columns(min(4, max(1, len(items))))
    for idx, item in enumerate(items):
        with cols[idx % len(cols)]:
            if item["thumbnail"] is not None:
                st.image(item["thumbnail"], width="stretch")
            is_active = item["image_key"] == selected_key
            label = f"{'● ' if is_active else ''}{item['name'][:16]}"
            if st.button(label, key=f"gallery_{item['image_key']}", width="stretch",
                         type="primary" if is_active else "secondary"):
                clicked = item["image_key"]
    return clicked
