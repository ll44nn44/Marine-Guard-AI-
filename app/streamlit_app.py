"""Streamlit entrypoint for MarineGuard AI V4 (no API server required).

Thin wiring only: page config, theme (implementing the supplied
MarineGuard_Design_Kit visual reference), brand mark, top navigation
across the four approved destinations (Home, Inspection, Inspection
History, Reports), and the cross-page navigation registry. All
model/inference logic stays in the unmodified ``inference.py``; every
other module is presentation, state, or service code.
"""
from __future__ import annotations

import streamlit as st

from state.navigation import PAGES
from ui_theme import apply_logo, inject_theme
from views.home import render_home
from views.inspection import render_inspection
from views.inspection_history import render_inspection_history
from views.reports import render_reports

st.set_page_config(page_title="MarineGuard AI", layout="wide")

inject_theme()

pages = [
    st.Page(render_home, title="Home", default=True, url_path="home"),
    st.Page(render_inspection, title="Inspection", url_path="inspection"),
    st.Page(render_inspection_history, title="Inspection History", url_path="inspection-history"),
    st.Page(render_reports, title="Reports", url_path="reports"),
]
PAGES["home"] = pages[0]
PAGES["inspection"] = pages[1]
PAGES["inspection_history"] = pages[2]
PAGES["reports"] = pages[3]

apply_logo()
navigation = st.navigation(pages, position="top")
navigation.run()
