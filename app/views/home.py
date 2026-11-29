"""Home: identity, a direct entry into the inspection workflow, and real
session-derived metrics. Composition follows
MarineGuard_Design_Kit/preview.html's Home section. Never a README,
never fictional statistics."""
from __future__ import annotations

import streamlit as st

from components.layout import render_empty_state, render_metrics, render_page_header, render_section_head
from state.navigation import go_to
from state.session import get_persistence_adapter, session_stats


def _hero() -> None:
    st.markdown(
        """
        <div class="mg-hero">
            <div class="mg-hero-copy">
                <div class="mg-eyebrow">From observation to action</div>
                <h2>Protect what lies beneath.</h2>
                <p>Analyze underwater imagery, review fishing gear detections and preserve your inspection findings.</p>
            </div>
            <div class="mg-hero-art" aria-hidden="true"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.container(key="hero_cta"):
        if st.button("Start Inspection →", type="primary"):
            go_to("inspection")


def render_home() -> None:
    render_page_header(
        "Marine intelligence workspace",
        "A clearer view beneath the surface.",
        "AI-assisted underwater inspection for human-verified marine findings.",
    )
    _hero()

    render_section_head("Workspace overview", "Current session")
    stats = session_stats()
    render_metrics([
        ("Images analyzed", stats["images_processed"]),
        ("Net candidates", stats["net"]),
        ("Rope candidates", stats["rope"]),
        ("Confirmed findings", stats["confirmed"]),
        ("Reviewed images", stats["confirmed"] + stats["rejected"]),
    ])
    st.markdown(
        '<p class="mg-muted" style="margin-top:10px;">Counts from this session\'s real model outputs and human review '
        "decisions. No accuracy claim is implied.</p>",
        unsafe_allow_html=True,
    )

    st.markdown('<div class="mg-section"></div>', unsafe_allow_html=True)
    head_cols = st.columns([5, 1])
    with head_cols[0]:
        st.markdown("<h2>Recent inspections</h2>", unsafe_allow_html=True)
    with head_cols[1]:
        if st.button("View history"):
            go_to("inspection_history")

    adapter = get_persistence_adapter()
    recent = adapter.list_inspections()[:5]
    if not recent:
        render_empty_state("No saved inspections yet", "Saved results will appear here.")
    else:
        for item in recent:
            with st.container(border=True):
                row = st.columns([3, 2, 2, 2, 1])
                with row[0]:
                    st.markdown(f"<strong>{item['id']}</strong><br/><span class='mg-muted'>{item['created_at'][:10]}</span>", unsafe_allow_html=True)
                with row[1]:
                    st.markdown(f"<span class='mg-muted'>{item['images_processed']} image(s)</span>", unsafe_allow_html=True)
                with row[2]:
                    st.markdown(f"<span class='mg-muted'>Net {item['confirmed_net']} · Rope {item['confirmed_rope']}</span>", unsafe_allow_html=True)
                with row[3]:
                    st.markdown(f"<span class='mg-muted'>{item['status']}</span>", unsafe_allow_html=True)
                with row[4]:
                    if st.button("Open", key=f"home_open_{item['id']}"):
                        st.session_state["history_open_id"] = item["id"]
                        go_to("inspection_history")
