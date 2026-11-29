"""Shared page-chrome components matching MarineGuard_Design_Kit/design.css:
eyebrows, page headings, KPI metric tiles, status pills, notices, and
empty states. No model or review logic lives here.
"""
from __future__ import annotations

import streamlit as st

STATUS_CLASS = {
    "Confirmed": "mg-status-ok",
    "Rejected": "mg-status-bad",
    "Pending": "mg-status-pending",
    "Not Created": "mg-status-pending",
    "Draft": "mg-status-pending",
    "Approved": "mg-status-ok",
    "In Review": "mg-status-pending",
    "Review Complete": "mg-status-ok",
    "Error": "mg-status-bad",
}


def render_eyebrow(text: str) -> None:
    st.markdown(f'<div class="mg-eyebrow">{text}</div>', unsafe_allow_html=True)


def render_page_header(eyebrow: str, title: str, subtitle: str | None = None) -> None:
    render_eyebrow(eyebrow)
    st.markdown(f"<h1>{title}</h1>", unsafe_allow_html=True)
    if subtitle:
        st.markdown(f'<p class="mg-body">{subtitle}</p>', unsafe_allow_html=True)


def render_section_head(title: str, meta: str | None = None) -> None:
    meta_html = f'<span class="mg-muted">{meta}</span>' if meta else ""
    st.markdown(f'<div class="mg-section-head"><h2>{title}</h2>{meta_html}</div>', unsafe_allow_html=True)


def render_steps(steps: list[str], current_index: int) -> None:
    parts = []
    for idx, label in enumerate(steps):
        if idx == current_index:
            parts.append(f"<strong>{idx + 1:02d}&nbsp;&nbsp;{label}</strong>")
        else:
            parts.append(f"<span>{idx + 1:02d}&nbsp;&nbsp;{label}</span>")
    st.markdown(f'<div class="mg-steps">{"".join(parts)}</div>', unsafe_allow_html=True)


def render_body(html: str) -> None:
    st.markdown(f'<p class="mg-body">{html}</p>', unsafe_allow_html=True)


def render_caption(html: str) -> None:
    st.markdown(f'<div class="mg-muted">{html}</div>', unsafe_allow_html=True)


def render_notice(html: str) -> None:
    st.markdown(f'<div class="mg-notice">{html}</div>', unsafe_allow_html=True)


def render_empty_state(title: str, body: str = "") -> None:
    body_html = f"<p>{body}</p>" if body else ""
    st.markdown(f'<div class="mg-empty"><div><h3>{title}</h3>{body_html}</div></div>', unsafe_allow_html=True)


def render_rule() -> None:
    st.markdown('<hr class="mg-rule"/>', unsafe_allow_html=True)


def status_badge(label: str, status_key: str | None = None) -> str:
    css_class = STATUS_CLASS.get(status_key or label, "")
    return f'<span class="mg-status {css_class}">{label}</span>'


def render_status_badge(label: str, status_key: str | None = None) -> None:
    st.markdown(status_badge(label, status_key), unsafe_allow_html=True)


def render_metrics(items: list[tuple[str, object]], paper: bool = False) -> None:
    """Static, non-interactive KPI tile row — real session data only."""
    cells = "".join(
        f'<div class="mg-metric"><span>{label}</span><strong>{value}</strong></div>'
        for label, value in items
    )
    wrapper_class = "mg-metrics mg-paper-metrics" if paper else "mg-metrics"
    st.markdown(f'<div class="{wrapper_class}">{cells}</div>', unsafe_allow_html=True)


def short_name(name: str, max_len: int = 40) -> str:
    """Visually shorten a long filename for display only — callers keep
    using the full, untruncated name for storage, export and detection
    records; the complete value stays reachable via the caller's own
    `title` attribute on hover."""
    return name if len(name) <= max_len else name[: max_len - 1] + "…"
