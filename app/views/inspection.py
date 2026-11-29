"""Inspection: the core MarineGuard AI workflow, with three progressively
disclosed states — upload, analysis (shown inline while it runs), and an
image-first results/review workspace. Composition follows
MarineGuard_Design_Kit/preview.html's Inspection section. Built entirely
on the existing, unmodified ``app.inference.predict`` function.
"""
from __future__ import annotations

import streamlit as st
from PIL import Image, UnidentifiedImageError

from components.gallery import render_processed_gallery, render_upload_gallery
from components.image_viewer import draw_annotations
from components.layout import (
    render_caption,
    render_empty_state,
    render_page_header,
    render_rule,
    render_section_head,
    render_steps,
    short_name,
    status_badge,
)
from components.review_panel import render_detection_list, render_review_controls
from state.navigation import go_to
from state.session import (
    STAGE_RESULTS,
    count_classes,
    get_annotated_image,
    get_image_tab,
    get_model_resource,
    get_or_predict,
    get_original_image,
    get_processed_images,
    get_selected_detection_index,
    get_selected_image_key,
    get_stage,
    image_hash,
    is_dirty,
    is_inspection_complete,
    mark_inspection_complete,
    record_images_uploaded,
    record_processed_image,
    remember_detections,
    remember_original_image,
    reset_session,
    save_current_inspection,
    set_image_tab,
    set_selected_image_key,
    set_stage,
)

SUPPORTED_TYPES = ["jpg", "jpeg", "png"]
MAX_FILE_SIZE_MB = 20
STEPS = ["Upload imagery", "Analyze images", "Review findings"]


@st.dialog("Image preview", width="large")
def _full_size_dialog(image) -> None:
    st.image(image, width="stretch")


def _validate_image(uploaded_file):
    try:
        raw = uploaded_file.getvalue()
    except Exception as exc:
        return None, f"Unreadable file: {exc}"
    if not raw:
        return None, "Empty file"
    if len(raw) > MAX_FILE_SIZE_MB * 1024 * 1024:
        return None, f"Exceeds {MAX_FILE_SIZE_MB} MB"
    try:
        with Image.open(uploaded_file) as probe:
            probe.verify()
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as im:
            return im.convert("RGB").copy(), None
    except (UnidentifiedImageError, OSError, ValueError):
        return None, "Unsupported or corrupted image"


def render_inspection() -> None:
    processed = get_processed_images()
    in_results = get_stage() == STAGE_RESULTS and bool(processed)

    header_cols = st.columns([5, 1.3], vertical_alignment="bottom")
    with header_cols[0]:
        render_page_header(
            "Workspace / Inspection", "Inspect underwater imagery",
            "Upload images, analyze fishing gear and review the findings.",
        )
    with header_cols[1]:
        if st.button("New Inspection", disabled=not processed, key="new_inspection_btn"):
            if is_dirty():
                st.session_state["_confirm_new_inspection"] = True
            else:
                reset_session()
            st.rerun()

    if st.session_state.get("_confirm_new_inspection"):
        st.markdown(
            '<div class="mg-notice">This inspection has unsaved changes. Starting a new one will discard them.</div>',
            unsafe_allow_html=True,
        )
        confirm_cols = st.columns([1, 1, 4])
        with confirm_cols[0]:
            if st.button("Discard", type="primary", key="discard_new_inspection"):
                reset_session()
                st.session_state["_confirm_new_inspection"] = False
                st.rerun()
        with confirm_cols[1]:
            if st.button("Cancel", key="cancel_new_inspection"):
                st.session_state["_confirm_new_inspection"] = False
                st.rerun()

    render_steps(STEPS, current_index=2 if in_results else 0)

    if in_results:
        _render_results_stage(processed)
    else:
        _render_upload_stage()


def _render_upload_stage() -> None:
    with st.container(border=True):
        uploaded_files = st.file_uploader(
            "Drag and drop underwater images",
            type=SUPPORTED_TYPES, accept_multiple_files=True, key="studio_upload",
            help="JPG, JPEG or PNG · up to 20 MB per file",
        )

    if not uploaded_files:
        return

    entries = []
    valid_files = []
    for f in uploaded_files:
        image, error = _validate_image(f)
        thumb = None
        if image is not None:
            thumb = image.copy()
            thumb.thumbnail((240, 240))
            valid_files.append((f, image))
        entries.append({"name": f.name, "thumbnail": thumb, "valid": image is not None, "error": error})

    render_section_head(f"{len(uploaded_files)} file(s) selected")
    render_upload_gallery(entries)

    st.write("")
    if st.button("Analyze Images", type="primary", disabled=not valid_files):
        record_images_uploaded(len(valid_files))
        model, lock = get_model_resource()
        progress = st.progress(0.0, text="Starting analysis…")
        failures = []
        for idx, (f, image) in enumerate(valid_files):
            progress.progress(idx / len(valid_files), text=f"Analyzing {f.name}…")
            try:
                key = image_hash(f.getvalue())
                annotated, detections = get_or_predict(key, image, model, lock)
                remember_original_image(key, image)
                remember_detections(key, detections)
                record_processed_image(key, f.name, image.width, image.height, detections)
            except Exception as exc:
                failures.append((f.name, str(exc)))
        progress.progress(1.0, text="Analysis complete.")
        st.session_state["_last_failures"] = failures
        set_stage(STAGE_RESULTS)
        processed = get_processed_images()
        if processed:
            set_selected_image_key(processed[0]["image_key"])
        st.rerun()


def _render_results_stage(processed: list[dict]) -> None:
    failures = st.session_state.pop("_last_failures", [])
    if failures:
        with st.expander(f"{len(failures)} image(s) failed during analysis"):
            for name, err in failures:
                st.markdown(f"<div class='mg-muted'>{name}: {err}</div>", unsafe_allow_html=True)

    valid_keys = [p["image_key"] for p in processed]
    selected_key = get_selected_image_key()
    if selected_key not in valid_keys:
        selected_key = valid_keys[0]
        set_selected_image_key(selected_key)

    render_section_head("Inspection workspace", "Save your progress at any time")
    if len(processed) > 1:
        gallery_items = []
        for p in processed:
            thumb = get_original_image(p["image_key"])
            if thumb is not None:
                thumb = thumb.copy()
                thumb.thumbnail((160, 160))
            gallery_items.append({"image_key": p["image_key"], "name": p["name"], "thumbnail": thumb})
        clicked = render_processed_gallery(gallery_items, selected_key)
        if clicked:
            set_selected_image_key(clicked)
            st.rerun()

    meta = next(p for p in processed if p["image_key"] == selected_key)
    detections = st.session_state.get("detections_by_image", {}).get(selected_key, [])
    original = get_original_image(selected_key)
    annotated_model = get_annotated_image(selected_key)

    image_col, review_col = st.columns([2.1, 1], gap="medium")

    with image_col, st.container(border=True):
        viewer_head_cols = st.columns([4, 1])
        with viewer_head_cols[0]:
            st.markdown("<h3>Image viewer</h3>", unsafe_allow_html=True)
        net_c, rope_c = count_classes(detections)
        st.markdown(
            f"<div class='mg-muted' title='{meta['name']}'>{short_name(meta['name'])} &middot; "
            f"{meta['width']}×{meta['height']} px &middot; Net {net_c} &middot; Rope {rope_c}</div>",
            unsafe_allow_html=True,
        )

        tab = get_image_tab(selected_key)
        with st.container(key="image_tabs"):
            tab_cols = st.columns([1, 1, 5])
            with tab_cols[0]:
                if st.button("Original", key=f"tab_orig_{selected_key}",
                             type="primary" if tab == "Original" else "secondary"):
                    set_image_tab(selected_key, "Original")
                    st.rerun()
            with tab_cols[1]:
                if st.button("Detection", key=f"tab_det_{selected_key}",
                             type="primary" if tab == "Detection" else "secondary"):
                    set_image_tab(selected_key, "Detection")
                    st.rerun()

        if tab == "Original" or not detections:
            display_image = original if original is not None else annotated_model
        else:
            selected_idx = get_selected_detection_index(selected_key)
            display_image = draw_annotations(original, detections, selected_idx) if original is not None else annotated_model

        with st.container(key="image_canvas"):
            if display_image is not None:
                st.image(display_image, width="stretch")
            else:
                render_empty_state("No analyzed image", "Actual model output appears here.")
        if display_image is not None and st.button("Enlarge", key=f"enlarge_{selected_key}"):
            _full_size_dialog(display_image)

    with review_col, st.container(border=True):
        st.markdown("<h2>Review findings</h2>", unsafe_allow_html=True)
        render_rule()

        if not detections:
            st.markdown(status_badge("No candidates"), unsafe_allow_html=True)
            st.markdown(
                "<p style='margin:16px 0' class='mg-body'>No fishing gear candidates were detected at the "
                "current model thresholds. This does not confirm the image is free of fishing gear.</p>",
                unsafe_allow_html=True,
            )
            if is_inspection_complete(selected_key):
                st.markdown(status_badge("Reviewed", status_key="Confirmed"), unsafe_allow_html=True)
            elif st.button("Mark reviewed — no gear found", key=f"complete_{selected_key}"):
                mark_inspection_complete(selected_key)
                st.rerun()
        else:
            selected_idx = render_detection_list(selected_key, detections)
            st.write("")
            render_review_controls(selected_key, detections, selected_idx)

        render_rule()
        bottom_cols = st.columns(2)
        with bottom_cols[0]:
            if st.button("Save Inspection", key="save_inspection_btn"):
                try:
                    inspection_id = save_current_inspection()
                except Exception as exc:
                    st.error(f"Could not save this inspection: {exc}")
                else:
                    st.success("Inspection saved successfully.")
                    render_caption(f"Reference: {inspection_id}")
        with bottom_cols[1]:
            if st.button("Continue to Report", type="primary", key="continue_report_btn"):
                go_to("reports")
