"""Cloud Demo Mode storage adapter — temporary, per-session Inspection
History for public hosting (e.g. Streamlit Community Cloud).

Implements the exact same public method signatures as
``services.persistence.PersistenceAdapter`` (``save_inspection``,
``update_report``, ``delete_inspection``, ``list_inspections``,
``load_inspection``) so ``views/*.py`` never needs to know which backend
is active — see ``state/session.py::get_persistence_adapter()``.

**Isolation guarantee**: every read and write goes through
``st.session_state`` directly, on every call — this object holds no
user data as instance attributes, so caching the object itself (it is
not cached — a fresh instance is created per call, see
``get_persistence_adapter()``) is irrelevant to isolation. Streamlit
gives each browser session its own, server-enforced ``session_state``
dict; this is not a guessable-ID scheme, it is the same mechanism every
other piece of per-user state in this app already relies on (review
decisions, uploaded images, the current stage). No two sessions can
read or write the same dict.

**Never use ``st.cache_resource`` here** — that cache is explicitly
shared across every visitor's session, which would silently re-create
the single-shared-database problem this module exists to avoid.

Documented limits (see ``docs`` in the handover package for the
reasoning): a session may hold at most ``MAX_SESSION_INSPECTIONS``
saved inspections and ``MAX_SESSION_IMAGES`` images in total; saving
beyond either cap evicts the oldest inspection first. This bounds
per-session memory on a hosted instance with limited RAM.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import streamlit as st

from services.persistence import SavedImage, SavedInspection

MAX_SESSION_INSPECTIONS = 10
MAX_SESSION_IMAGES = 30
_STATE_KEY = "_cloud_session_inspections"


class SessionAdapter:
    """Stateless wrapper: all data lives in ``st.session_state``, scoped
    to the current visitor's own session only."""

    def _store(self) -> dict:
        return st.session_state.setdefault(_STATE_KEY, {})

    def _total_images(self, store: dict) -> int:
        return sum(len(rec["images"]) for rec in store.values())

    def _evict_oldest_if_needed(self, store: dict, incoming_images: int) -> None:
        def oldest_id():
            return min(store, key=lambda k: store[k]["created_at"]) if store else None

        while len(store) >= MAX_SESSION_INSPECTIONS or self._total_images(store) + incoming_images > MAX_SESSION_IMAGES:
            victim = oldest_id()
            if victim is None:
                break
            store.pop(victim, None)

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------
    def save_inspection(self, inspection_id: str | None, images: list[SavedImage]) -> str:
        store = self._store()
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        inspection_id = inspection_id or f"insp-{uuid.uuid4().hex[:10]}"

        existing = store.get(inspection_id)
        if existing is None:
            self._evict_oldest_if_needed(store, len(images))
            existing = {
                "id": inspection_id, "created_at": now, "updated_at": now,
                "status": "In Review", "report_status": "Not Created",
                "report_text": None, "report_source": None, "report_snapshot_hash": None,
                "images": {},
            }
            store[inspection_id] = existing

        existing["updated_at"] = now
        for image in images:
            existing["images"][image.image_key] = {
                "name": image.name, "width": image.width, "height": image.height,
                "original_png": image.original_png, "annotated_png": image.annotated_png,
                "inspection_complete": image.inspection_complete,
                "detections": [dict(d) for d in image.detections],
            }
        pending = any(
            d.get("status", "Pending") == "Pending"
            for img in existing["images"].values() for d in img["detections"]
        )
        existing["status"] = "In Review" if pending else "Review Complete"
        return inspection_id

    def update_report(self, inspection_id: str, text: str, source: str, status: str, snapshot_hash: str) -> None:
        store = self._store()
        record = store.get(inspection_id)
        if record is None:
            return
        record["report_text"] = text
        record["report_source"] = source
        record["report_status"] = status
        record["report_snapshot_hash"] = snapshot_hash
        record["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def delete_inspection(self, inspection_id: str) -> None:
        self._store().pop(inspection_id, None)

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------
    def list_inspections(self) -> list[dict]:
        store = self._store()
        summaries = []
        for rec in store.values():
            dets = [d for img in rec["images"].values() for d in img["detections"]]
            confirmed_net = sum(1 for d in dets if d.get("status") == "Confirmed" and d["class_name"].lower() == "net")
            confirmed_rope = sum(1 for d in dets if d.get("status") == "Confirmed" and d["class_name"].lower() == "rope")
            summaries.append({
                "id": rec["id"], "created_at": rec["created_at"], "updated_at": rec["updated_at"],
                "status": rec["status"], "report_status": rec["report_status"],
                "images_processed": len(rec["images"]),
                "confirmed_net": confirmed_net, "confirmed_rope": confirmed_rope,
            })
        return sorted(summaries, key=lambda s: s["updated_at"], reverse=True)

    def load_inspection(self, inspection_id: str) -> SavedInspection | None:
        rec = self._store().get(inspection_id)
        if rec is None:
            return None
        images = [
            SavedImage(
                image_key=key, name=img["name"], width=img["width"], height=img["height"],
                original_png=img["original_png"], annotated_png=img["annotated_png"],
                inspection_complete=img["inspection_complete"],
                detections=[dict(d) for d in img["detections"]],
            )
            for key, img in rec["images"].items()
        ]
        return SavedInspection(
            id=rec["id"], created_at=rec["created_at"], updated_at=rec["updated_at"],
            status=rec["status"], report_status=rec["report_status"],
            report_text=rec["report_text"], report_source=rec["report_source"],
            report_snapshot_hash=rec["report_snapshot_hash"], images=images,
        )
