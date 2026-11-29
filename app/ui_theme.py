"""Design tokens and shared CSS for MarineGuard AI V4.

Implements the palette, typography, spacing and component geometry from
the supplied `MarineGuard_Design_Kit/design.css` reference, translated
onto real Streamlit DOM elements. Selectors are scoped to Streamlit's
own stable `data-testid` attributes and to `st-key-<key>` classes that
`st.container(key=...)` / widgets with `key=...` are documented to add
— never to generated `st-emotion-cache-*` class names, which are not
stable across Streamlit versions.

UI-only. No model, inference, or detection logic lives in this module.
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
LOGO_PATH = ASSETS_DIR / "header_logo.svg"  # icon + "MarineGuard AI" wordmark combined
OCEAN_SVG_PATH = ASSETS_DIR / "ocean.svg"

# Palette — matches MarineGuard_Design_Kit/design.css :root exactly.
COLOR_BG = "#f7f6f2"
COLOR_SURFACE = "#ffffff"
COLOR_NAVY = "#163b52"
COLOR_DEEP = "#0b1929"
COLOR_MARINE = "#286a89"
COLOR_MIST = "#dfeaf0"
COLOR_MUTED = "#526b79"
COLOR_BORDER = "#d7e1e6"
COLOR_ACCENT = "#80d9d3"
COLOR_OK = "#287b63"
COLOR_BAD = "#b64f51"

CLASS_NET = "#b8842e"
CLASS_ROPE = "#1c7fa0"

FONT_STACK = "'IBM Plex Sans','Segoe UI',Arial,sans-serif"


def _ocean_svg_inline() -> str:
    if OCEAN_SVG_PATH.is_file():
        return OCEAN_SVG_PATH.read_text(encoding="utf-8")
    return ""


def _css() -> str:
    ocean = _ocean_svg_inline()
    import base64

    ocean_b64 = base64.b64encode(ocean.encode("utf-8")).decode("ascii") if ocean else ""
    ocean_data_uri = f"data:image/svg+xml;base64,{ocean_b64}" if ocean_b64 else ""

    return f"""
<style>
:root {{
    --bg: {COLOR_BG}; --surface: {COLOR_SURFACE}; --navy: {COLOR_NAVY}; --deep: {COLOR_DEEP};
    --marine: {COLOR_MARINE}; --mist: {COLOR_MIST}; --muted: {COLOR_MUTED}; --border: {COLOR_BORDER};
    --accent: {COLOR_ACCENT}; --ok: {COLOR_OK}; --bad: {COLOR_BAD}; --radius: 12px;
    --net: {CLASS_NET}; --rope: {CLASS_ROPE};
}}

html, body, [class*="css"] {{ font-family: {FONT_STACK}; }}
[data-testid="stAppViewContainer"] {{ background: var(--bg); }}

/* ---- Header / top navigation (real Streamlit DOM, stable testids) ---- */
[data-testid="stHeader"] {{
    background: var(--surface) !important;
    border-bottom: 1px solid var(--border);
    min-height: 76px;
    padding: 0 4vw;
}}
/* Combined icon+wordmark logo: fix height, let width follow the SVG's
   own aspect ratio so the "MarineGuard AI" text is not squashed into a
   square box (the earlier icon-only logo looked incomplete without a
   visible wordmark beside it). */
[data-testid="stHeaderLogo"] {{ width: auto !important; height: 34px !important; max-width: none !important; }}
[data-testid="stTopNav"] {{ gap: 28px; }}
[data-testid="stTopNavLink"] {{
    color: var(--muted) !important;
    font-weight: 500;
    border-bottom: 3px solid transparent !important;
    padding-top: 24px !important;
    padding-bottom: 21px !important;
}}
[data-testid="stTopNavLink"][aria-current="page"] {{
    color: var(--marine) !important;
    border-bottom: 3px solid var(--marine) !important;
    font-weight: 650;
}}

[data-testid="stMainBlockContainer"], .block-container {{
    max-width: 1440px;
    padding-top: 36px;
    padding-bottom: 48px;
    padding-left: 4vw;
    padding-right: 4vw;
}}

/* !important required: Streamlit's own per-block generated classes
   (.st-emotion-cache-* h1/h2/h3) set font-size with specificity this
   plain-tag selector cannot otherwise beat, and the generated class
   names are not stable across versions so they cannot be targeted
   directly. */
h1, h2, h3 {{ color: var(--navy) !important; margin: 0; }}
h1 {{ font-size: 40px !important; line-height: 1.14 !important; letter-spacing: -1.3px; font-weight: 650 !important; margin: 9px 0 10px !important; }}
h2 {{ font-size: 23px !important; line-height: 1.3 !important; font-weight: 650 !important; letter-spacing: -.35px; }}
h3 {{ font-size: 17px !important; font-weight: 600 !important; }}
@media (max-width: 640px) {{ h1 {{ font-size: 32px !important; }} }}
/* No bare `p` color rule: Streamlit renders every button's own label
   text as a plain <p> inside the button (confirmed via live DOM
   inspection), so a global `p` color rule silently repaints every
   button label — this caused the V4.1 contrast regression. Secondary
   text uses the explicit .mg-muted / .mg-body classes instead. */
p {{ margin: 0; }}

.mg-eyebrow {{ font-size: 12px; letter-spacing: .14em; font-weight: 650; color: var(--marine); text-transform: uppercase; }}
.mg-tag {{ font-size: 12px; letter-spacing: .08em; color: var(--muted); }}
.mg-muted {{ font-size: 13px; color: var(--muted); }}
.mg-body {{ font-size: 16px; color: var(--muted); line-height: 1.55; }}

.mg-page-head {{ display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; }}
.mg-section {{ margin-top: 30px; }}
.mg-section-head {{ display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; margin-bottom: 15px; }}

/* ---- Hero banner (static HTML shell; the real CTA button sits in a
   keyed container immediately after, pulled up to look continuous) ---- */
.mg-hero {{
    position: relative; overflow: hidden; display: grid; grid-template-columns: 1.25fr .75fr;
    min-height: 260px; border-radius: 16px 16px 0 0; background: var(--deep); color: #fff;
    margin: 26px 0 0 0;
}}
.mg-hero-copy {{ padding: 36px 40px 20px 40px; z-index: 1; }}
.mg-hero .mg-eyebrow {{ color: var(--accent); }}
/* !important here beats the global h1/h2/h3 !important rules above
   (same specificity trick, scoped higher): without it the hero
   heading silently fell back to navy-on-navy at 23px — a real
   contrast + sizing regression found via live computed-style
   inspection, not just source review. */
.mg-hero h2 {{ font-size: 36px !important; line-height: 1.18 !important; margin: 16px 0 12px !important; letter-spacing: -.8px; color: #fff !important; }}
.mg-hero p {{ color: #d5e5ef !important; max-width: 470px; }}
.mg-hero-art {{ background: url('{ocean_data_uri}') center/cover no-repeat; min-height: 250px; }}
.st-key-hero_cta {{
    background: var(--deep) !important; border-radius: 0 0 16px 16px; margin-top: -16px !important;
    padding: 0 40px 28px 40px !important;
}}
.st-key-hero_cta .stButton > button, .st-key-hero_cta .stButton > button[kind="primary"] {{
    background: var(--accent) !important; border: 1px solid var(--accent) !important; color: var(--deep) !important; font-weight: 650;
}}
.st-key-hero_cta .stButton > button:hover, .st-key-hero_cta .stButton > button[kind="primary"]:hover {{ background: #8ce0da !important; }}

/* ---- Buttons ---- */
.stButton > button, .stDownloadButton > button, .stLinkButton > a {{
    border: 1px solid var(--border); background: var(--surface); color: var(--navy);
    border-radius: 8px; min-height: 44px; padding: 10px 19px; font-weight: 600; font-size: 14px;
    white-space: nowrap;
}}
.stButton > button:hover, .stLinkButton > a:hover {{ background: var(--mist); border-color: var(--border); }}
.stButton > button[kind="primary"], .stDownloadButton > button {{
    background: var(--marine); border-color: var(--marine); color: #fff;
}}
.stButton > button[kind="primary"]:hover, .stDownloadButton > button:hover {{ background: #19536d; }}
.stButton > button:focus-visible {{ outline: 3px solid #77cbd2; outline-offset: 2px; }}

/* ---- Panels / cards ---- */
.mg-panel {{
    background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 24px;
}}
[data-testid="stVerticalBlockBorderWrapper"] {{ border-color: var(--border) !important; border-radius: var(--radius) !important; }}

/* ---- KPI metrics grid (static, non-interactive) ---- */
.mg-metrics {{ display: grid; grid-template-columns: repeat(5, minmax(0,1fr)); gap: 14px; }}
.mg-metric {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 22px 20px; min-height: 112px; }}
.mg-metric span {{ display: block; color: var(--muted); font-size: 13px; }}
.mg-metric strong {{ font-size: 36px; line-height: 1.15; font-weight: 600; display: block; margin-top: 8px; font-variant-numeric: tabular-nums; color: var(--navy); }}
@media (max-width: 1000px) {{ .mg-metrics {{ grid-template-columns: repeat(3, minmax(0,1fr)); }} .mg-hero {{ grid-template-columns: 1fr; }} }}
@media (max-width: 640px) {{ .mg-metrics {{ grid-template-columns: repeat(2, minmax(0,1fr)); }} }}

.mg-empty {{ display: grid; place-items: center; text-align: center; min-height: 140px; gap: 8px; color: var(--muted); background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 24px; }}

/* ---- Steps indicator ---- */
.mg-steps {{ display: flex; gap: 24px; margin: 26px 0 20px; font-size: 14px; color: var(--muted); flex-wrap: wrap; }}
.mg-steps strong {{ color: var(--marine); }}

/* ---- Upload dropzone (real st.file_uploader, styled) ---- */
[data-testid="stFileUploaderDropzone"] {{
    background: #f4f8fa !important; border: 1.5px dashed #91acbc !important; border-radius: 12px !important;
}}

/* ---- Image canvas (dark viewer frame) ---- */
.st-key-image_canvas {{ background: var(--deep) !important; border-radius: 10px !important; padding: 24px !important; }}
.st-key-image_canvas *, .mg-canvas-empty, .mg-canvas-empty p {{ color: #b4cbd8 !important; }}
.mg-canvas-empty {{ display: grid; place-items: center; min-height: 290px; text-align: center; }}
.mg-canvas-empty h3 {{ color: #fff !important; }}

/* ---- Tabs (real buttons, scoped to a keyed container -> true underline look) ---- */
.st-key-image_tabs {{ border-bottom: 1px solid var(--border); margin: 16px 0; padding-bottom: 0 !important; }}
.st-key-image_tabs .stButton > button {{
    border: none !important; background: transparent !important; border-radius: 0 !important;
    border-bottom: 2px solid transparent !important; color: var(--muted) !important; min-height: 32px !important;
    padding: 0 0 10px 0 !important; font-weight: 500;
}}
.st-key-image_tabs .stButton > button[kind="primary"] {{
    color: var(--marine) !important; border-bottom: 2px solid var(--marine) !important; font-weight: 600;
}}
.st-key-image_tabs .stButton > button:hover {{ background: transparent !important; }}

/* ---- Status pills ---- */
/* Exact approved foreground/background pairs (not alpha-blended tints,
   to guarantee the specified contrast regardless of what they sit on). */
.mg-status {{ display: inline-block; padding: 4px 10px; border-radius: 5px; font-size: 12px; font-weight: 600; }}
.mg-status-pending {{ background: #f4ede0; color: #80602b; }}
.mg-status-ok {{ background: #e5eee8; color: var(--ok); }}
.mg-status-bad {{ background: #f6e7e7; color: var(--bad); }}

.mg-rule {{ border: 0; border-top: 1px solid var(--border); margin: 20px 0; }}

/* ---- History table ---- */
.st-key-history_table_head {{ background: #edf3f6 !important; border-radius: 8px; padding: 12px 0 !important; }}
.mg-table-head-cell {{ color: var(--muted); font-size: 12px; letter-spacing: .03em; font-weight: 600; }}
[class*="st-key-history_row_"] {{ border-bottom: 1px solid var(--border); padding: 6px 0 !important; }}

/* ---- Reports "paper" document ---- */
.st-key-report_paper {{ background: var(--surface) !important; border: 1px solid var(--border) !important; border-top: 5px solid var(--navy) !important; padding: 38px !important; border-radius: 3px !important; }}
.mg-paper-metrics {{ display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 10px; }}
.mg-paper-metrics .mg-metric {{ padding: 12px; min-height: 80px; }}
.mg-paper-metrics .mg-metric strong {{ font-size: 24px; }}

.mg-notice {{ background: #edf3f6; border-left: 3px solid var(--marine); padding: 13px 15px; font-size: 14px; color: var(--navy); margin: 16px 0; border-radius: 0 6px 6px 0; }}

.mg-foot {{ margin-top: 26px; color: var(--muted); font-size: 12px; }}

[data-testid="stMetricValue"] {{ color: var(--navy); }}
[data-testid="stMetricLabel"] {{ color: var(--muted); font-size: 13px; }}
[data-testid="stCaptionContainer"] {{ color: var(--muted); font-size: 13px; }}

a {{ color: var(--marine); }}

@media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; animation: none !important; }} }}
</style>
"""


def inject_theme() -> None:
    st.markdown(_css(), unsafe_allow_html=True)


def apply_logo() -> None:
    """Place the MarineGuard AI mark in the top navigation bar (st.logo
    renders next to st.navigation's "top" position automatically)."""
    if LOGO_PATH.is_file():
        st.logo(str(LOGO_PATH))
