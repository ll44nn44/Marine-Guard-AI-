"""Session-state management for MarineGuard AI.

This module owns every read/write of ``_state()``. Views and
components call these functions instead of touching session state
directly, so the storage shape can change in one place.

The only calls into the model layer are the existing, unmodified
``load_model()`` / ``predict()`` from ``app.inference``. Review
decisions are stored separately from raw predictions and are never
written back into a prediction dict.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

import streamlit as st

from inference import load_model, png_bytes, predict
from services.persistence import PersistenceAdapter, SavedImage, SavedInspection
from state.schemas import ReviewStatus

MODEL_FILE = Path(__file__).resolve().parent.parent.parent / "models" / "best.pt"
EXPECTED_CHECKPOINT_SHA256 = "2719a2bf1e07f922e70c65230871529ad1303b1f706e6f33beb98ad7812a2005"


def _state() -> dict:
    """Indirection over ``st.session_state`` so unit tests can substitute a
    plain dict without needing a live Streamlit script-run context."""
    return st.session_state


# ---------------------------------------------------------------------------
# Model resource
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner="Loading the MarineGuard detection model...")
def get_model_resource():
    """Load the checkpoint once per app process; a lock serializes the
    shared Ultralytics object across concurrent Streamlit sessions."""
    return load_model(MODEL_FILE), Lock()


STORAGE_MODE_ENV_VAR = "MARINEGUARD_STORAGE_MODE"


def get_storage_mode() -> str:
    """"local" (persistent, shared SQLite file — single-machine use only)
    or "session" (temporary, per-visitor, in-memory — the safe default
    for public hosting). Missing or invalid values always fall back to
    "session", never to the shared file, per the documented safety rule:
    a public-hosting visitor can never force local/shared storage."""
    raw = os.environ.get(STORAGE_MODE_ENV_VAR, "").strip().lower()
    return "local" if raw == "local" else "session"


@st.cache_resource(show_spinner=False)
def _get_local_adapter() -> PersistenceAdapter:
    """One shared SQLite connection, cached — safe only because Local
    Mode is a single person's own machine, never a public deployment."""
    return PersistenceAdapter()


def get_persistence_adapter():
    """Returns a ``PersistenceAdapter`` (Local Mode) or a fresh, stateless
    ``SessionAdapter`` (Cloud Demo Mode) per ``get_storage_mode()``. The
    session adapter is deliberately never wrapped in ``st.cache_resource``
    — it holds no user data itself (everything lives in
    ``st.session_state``), so there is nothing to cache, and caching the
    *object* would not leak data between sessions, but constructing a
    trivial, stateless object fresh each call keeps that guarantee
    obvious on inspection rather than relying on a subtle invariant."""
    if get_storage_mode() == "local":
        return _get_local_adapter()
    from services.session_storage import SessionAdapter
    return SessionAdapter()


def checkpoint_sha256() -> str | None:
    """Return the current checkpoint's SHA-256, or None if it is missing."""
    if not MODEL_FILE.is_file():
        return None
    digest = hashlib.sha256()
    with MODEL_FILE.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checkpoint_matches_documented_baseline() -> bool:
    actual = checkpoint_sha256()
    return actual is not None and actual.lower() == EXPECTED_CHECKPOINT_SHA256.lower()


# ---------------------------------------------------------------------------
# Image identity, original/annotated cache, and prediction cache
# ---------------------------------------------------------------------------
def image_hash(data: bytes) -> str:
    """Stable per-image identifier used for caching and review-state keys."""
    return hashlib.md5(data).hexdigest()[:12]


def normalize_class_name(class_name: str) -> str:
    return str(class_name).strip().lower()


def count_classes(detections: list[dict]) -> tuple[int, int]:
    net = sum(1 for d in detections if normalize_class_name(d["class_name"]) == "net")
    rope = sum(1 for d in detections if normalize_class_name(d["class_name"]) == "rope")
    return net, rope


def get_or_predict(image_key: str, original, model, lock):
    """Reuse a cached prediction for this exact image instead of re-running
    inference on every Streamlit rerun (e.g. clicking Confirm/Reject)."""
    cache = _state().setdefault("prediction_cache", {})
    if image_key not in cache:
        with lock:
            cache[image_key] = predict(original, model)
        if len(cache) > 24:
            oldest = next(iter(cache))
            if oldest != image_key:
                cache.pop(oldest, None)
    return cache[image_key]


def remember_original_image(image_key: str, image) -> None:
    cache = _state().setdefault("original_images", {})
    cache[image_key] = image
    if len(cache) > 24:
        oldest = next(iter(cache))
        if oldest != image_key:
            cache.pop(oldest, None)


def get_original_image(image_key: str):
    return _state().get("original_images", {}).get(image_key)


def get_annotated_image(image_key: str):
    cached = _state().get("prediction_cache", {}).get(image_key)
    return cached[0] if cached else None


# ---------------------------------------------------------------------------
# Inspection workspace stage (progressive disclosure)
# ---------------------------------------------------------------------------
STAGE_UPLOAD = "upload"
STAGE_ANALYSIS = "analysis"
STAGE_RESULTS = "results"


def get_stage() -> str:
    return _state().get("inspection_stage", STAGE_UPLOAD)


def set_stage(stage: str) -> None:
    _state()["inspection_stage"] = stage


def get_selected_image_key() -> str | None:
    return _state().get("selected_image_key")


def set_selected_image_key(image_key: str) -> None:
    _state()["selected_image_key"] = image_key


def get_selected_detection_index(image_key: str) -> int | None:
    return _state().get("selected_detection_by_image", {}).get(image_key)


def set_selected_detection_index(image_key: str, index: int | None) -> None:
    store = _state().setdefault("selected_detection_by_image", {})
    store[image_key] = index


def get_image_tab(image_key: str) -> str:
    return _state().get("image_tab_by_key", {}).get(image_key, "Detection")


def set_image_tab(image_key: str, tab: str) -> None:
    store = _state().setdefault("image_tab_by_key", {})
    store[image_key] = tab


# ---------------------------------------------------------------------------
# Dirty tracking (for "discard unsaved work?" confirmation)
# ---------------------------------------------------------------------------
def mark_dirty() -> None:
    _state()["session_dirty"] = True


def clear_dirty() -> None:
    _state()["session_dirty"] = False


def is_dirty() -> bool:
    return bool(_state().get("session_dirty", False)) and len(get_processed_images()) > 0


# ---------------------------------------------------------------------------
# Processed-image log (session-only; feeds Home + Reports metrics)
# ---------------------------------------------------------------------------
def record_processed_image(image_key: str, name: str, width: int, height: int, detections: list[dict]) -> None:
    """Idempotent per image_key so reruns do not double-count."""
    processed = _state().setdefault("processed_images", [])
    if any(p["image_key"] == image_key for p in processed):
        return
    net, rope = count_classes(detections)
    processed.append(
        {
            "image_key": image_key,
            "name": name,
            "width": width,
            "height": height,
            "net": net,
            "rope": rope,
            "total": len(detections),
        }
    )
    mark_dirty()


def get_processed_images() -> list[dict]:
    return _state().get("processed_images", [])


def mark_inspection_complete(image_key: str) -> None:
    """Record that a reviewer examined an image with no detections and
    found nothing to confirm, without claiming the model verified this."""
    completed = _state().setdefault("inspection_complete", set())
    completed.add(image_key)
    mark_dirty()


def is_inspection_complete(image_key: str) -> bool:
    return image_key in _state().get("inspection_complete", set())


# ---------------------------------------------------------------------------
# Review decisions (separate from raw predictions)
# ---------------------------------------------------------------------------
def _review_store() -> dict:
    return _state().setdefault("review_decisions", {})


def get_review_decision(image_key: str, detection_index: int) -> dict:
    image_store = _review_store().setdefault(image_key, {})
    return image_store.setdefault(
        detection_index, {"status": ReviewStatus.PENDING.value, "note": ""}
    )


def set_review_status(image_key: str, detection_index: int, status: str) -> None:
    entry = get_review_decision(image_key, detection_index)
    entry["status"] = status
    entry["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    mark_dirty()


def set_review_note(image_key: str, detection_index: int, note: str) -> None:
    entry = get_review_decision(image_key, detection_index)
    entry["note"] = note
    entry["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    mark_dirty()


def review_decisions_for_image(image_key: str) -> dict:
    return _review_store().get(image_key, {})


def all_review_records() -> list[dict]:
    """Flatten session review decisions, joined with the matching
    detection, into exportable ``ReviewRecord``-shaped dicts."""
    records: list[dict] = []
    detections_by_image = _state().get("detections_by_image", {})
    name_by_image = {p["image_key"]: p["name"] for p in get_processed_images()}
    for image_key, decisions in _review_store().items():
        detections = detections_by_image.get(image_key, [])
        for index, decision in decisions.items():
            if index >= len(detections):
                continue
            det = detections[index]
            records.append(
                {
                    "image_key": image_key,
                    "image_name": name_by_image.get(image_key, image_key),
                    "detection_index": index,
                    "class_id": det["class_id"],
                    "class_name": det["class_name"],
                    "confidence": det["confidence"],
                    "box_xyxy": det["box_xyxy"],
                    "status": decision.get("status", ReviewStatus.PENDING.value),
                    "reviewer_note": decision.get("note", ""),
                    "updated_at": decision.get("updated_at", ""),
                }
            )
    return records


def remember_detections(image_key: str, detections: list[dict]) -> None:
    """Keep the raw prediction list addressable by image_key so review
    records can be reconstructed without mutating the original list."""
    _state().setdefault("detections_by_image", {})[image_key] = detections


def review_counts() -> dict[str, int]:
    confirmed = rejected = pending = 0
    for decisions in _review_store().values():
        for decision in decisions.values():
            status = decision.get("status", ReviewStatus.PENDING.value)
            if status == ReviewStatus.CONFIRMED.value:
                confirmed += 1
            elif status == ReviewStatus.REJECTED.value:
                rejected += 1
            else:
                pending += 1
    return {"confirmed": confirmed, "rejected": rejected, "pending": pending}


def confirmed_counts_by_class() -> tuple[int, int]:
    net = rope = 0
    for record in all_review_records():
        if record["status"] != ReviewStatus.CONFIRMED.value:
            continue
        if normalize_class_name(record["class_name"]) == "net":
            net += 1
        elif normalize_class_name(record["class_name"]) == "rope":
            rope += 1
    return net, rope


def export_review_records_json() -> str:
    return json.dumps(all_review_records(), indent=2)


def import_review_records_json(payload: str) -> int:
    """Restore previously exported review decisions into this session.
    Returns the number of records imported. Unknown image/detection
    pairs are skipped rather than raising."""
    records = json.loads(payload)
    imported = 0
    for record in records:
        try:
            image_key = record["image_key"]
            index = int(record["detection_index"])
            set_review_status(image_key, index, record.get("status", ReviewStatus.PENDING.value))
            set_review_note(image_key, index, record.get("reviewer_note", ""))
            imported += 1
        except (KeyError, TypeError, ValueError):
            continue
    return imported


# ---------------------------------------------------------------------------
# Session-wide stats (Home page) — real data only, no invented metrics
# ---------------------------------------------------------------------------
def session_stats() -> dict:
    processed = get_processed_images()
    counts = review_counts()
    return {
        "images_uploaded": _state().get("images_uploaded", 0),
        "images_processed": len(processed),
        "candidate_detections": sum(p["total"] for p in processed),
        "net": sum(p["net"] for p in processed),
        "rope": sum(p["rope"] for p in processed),
        "confirmed": counts["confirmed"],
        "rejected": counts["rejected"],
        "pending": counts["pending"],
    }


def record_images_uploaded(count: int) -> None:
    _state()["images_uploaded"] = _state().get("images_uploaded", 0) + count


def reset_session() -> None:
    """Explicit new-inspection workflow: discard uploads, predictions and
    review decisions, but never the cached model resource."""
    for key in (
        "processed_images",
        "prediction_cache",
        "original_images",
        "detections_by_image",
        "review_decisions",
        "inspection_complete",
        "images_uploaded",
        "studio_results",
        "studio_signature",
        "report_payload",
        "report_text",
        "report_status",
        "report_source",
        "current_inspection_id",
        "session_dirty",
        "inspection_stage",
        "selected_image_key",
        "selected_detection_by_image",
    ):
        _state().pop(key, None)


# ---------------------------------------------------------------------------
# Inspection History: current-session <-> SQLite bridge
# ---------------------------------------------------------------------------
def get_current_inspection_id() -> str | None:
    return _state().get("current_inspection_id")


def set_current_inspection_id(inspection_id: str) -> None:
    _state()["current_inspection_id"] = inspection_id


def gather_images_for_save() -> list[SavedImage]:
    """Build the SQLite-ready snapshot of everything processed in this
    session so far, including current review decisions and notes."""
    detections_by_image = _state().get("detections_by_image", {})
    images: list[SavedImage] = []
    for meta in get_processed_images():
        key = meta["image_key"]
        detections = detections_by_image.get(key, [])
        decisions = review_decisions_for_image(key)
        detections_with_status = []
        for idx, det in enumerate(detections):
            decision = decisions.get(idx, {"status": ReviewStatus.PENDING.value, "note": ""})
            detections_with_status.append({**det, "status": decision.get("status", ReviewStatus.PENDING.value), "note": decision.get("note", "")})
        original = get_original_image(key)
        annotated = get_annotated_image(key)
        if original is None or annotated is None:
            continue
        images.append(SavedImage(
            image_key=key,
            name=meta["name"],
            width=meta["width"],
            height=meta["height"],
            original_png=png_bytes(original),
            annotated_png=png_bytes(annotated),
            inspection_complete=is_inspection_complete(key),
            detections=detections_with_status,
        ))
    return images


def save_current_inspection() -> str:
    adapter = get_persistence_adapter()
    images = gather_images_for_save()
    inspection_id = adapter.save_inspection(get_current_inspection_id(), images)
    set_current_inspection_id(inspection_id)
    clear_dirty()
    return inspection_id


def load_inspection_into_session(saved: SavedInspection) -> None:
    """Load a saved inspection back into live session state so the
    Inspection workspace can resume reviewing it, without re-running
    inference."""
    import io

    from PIL import Image

    reset_session()
    set_current_inspection_id(saved.id)
    for image in saved.images:
        original = Image.open(io.BytesIO(image.original_png)).convert("RGB")
        annotated = Image.open(io.BytesIO(image.annotated_png)).convert("RGB")
        remember_original_image(image.image_key, original)
        _state().setdefault("prediction_cache", {})[image.image_key] = (annotated, image.detections)
        remember_detections(image.image_key, image.detections)
        record_processed_image(image.image_key, image.name, image.width, image.height, image.detections)
        if image.inspection_complete:
            mark_inspection_complete(image.image_key)
        for idx, det in enumerate(image.detections):
            set_review_status(image.image_key, idx, det.get("status", ReviewStatus.PENDING.value))
            set_review_note(image.image_key, idx, det.get("note", ""))
    clear_dirty()
    set_stage(STAGE_RESULTS)
    if saved.images:
        set_selected_image_key(saved.images[0].image_key)
