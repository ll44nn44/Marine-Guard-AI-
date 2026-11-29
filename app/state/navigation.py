"""Shared page registry so views can switch pages without a circular
import on ``streamlit_app.py``.

``streamlit_app.py`` populates ``PAGES`` once, right after creating the
``st.Page`` objects. Any view can then call ``go_to("inspection")`` from
inside a button handler.
"""
from __future__ import annotations

import streamlit as st

PAGES: dict[str, object] = {}


def go_to(name: str) -> None:
    page = PAGES.get(name)
    if page is None:
        raise KeyError(f"Unknown page '{name}'. Registered pages: {list(PAGES)}")
    st.switch_page(page)
