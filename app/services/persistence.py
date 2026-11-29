"""Local SQLite persistence adapter for Inspection History.

This is an **isolated local-preview adapter**, not the team's final
shared persistence service. No compatible persistence implementation was
found anywhere in the supplied project (see
``docs/UI_INTEGRATION_CONTRACT.md``), so this module exists to give
"Inspection History" real, restart-durable behavior in the standalone
preview, behind an interface the team can replace later without
touching any view code.

Data lives in its own SQLite file, kept separate from the model,
datasets, notebooks, and source code, at a configurable local directory
(default: ``<repo root>/local_data/marineguard.sqlite3``).
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "local_data"
DEFAULT_DB_PATH = DEFAULT_DATA_DIR / "marineguard.sqlite3"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS inspections (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'In Review',
    report_status TEXT NOT NULL DEFAULT 'Not Created',
    report_text TEXT,
    report_source TEXT,
    report_snapshot_hash TEXT
);

CREATE TABLE IF NOT EXISTS images (
    inspection_id TEXT NOT NULL REFERENCES inspections(id) ON DELETE CASCADE,
    image_key TEXT NOT NULL,
    name TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    original_png BLOB NOT NULL,
    annotated_png BLOB NOT NULL,
    inspection_complete INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (inspection_id, image_key)
);

CREATE TABLE IF NOT EXISTS detections (
    inspection_id TEXT NOT NULL REFERENCES inspections(id) ON DELETE CASCADE,
    image_key TEXT NOT NULL,
    detection_index INTEGER NOT NULL,
    class_id INTEGER NOT NULL,
    class_name TEXT NOT NULL,
    confidence REAL NOT NULL,
    box_xyxy TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending',
    note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (inspection_id, image_key, detection_index)
);
"""


@dataclass
class SavedImage:
    image_key: str
    name: str
    width: int
    height: int
    original_png: bytes
    annotated_png: bytes
    inspection_complete: bool = False
    detections: list[dict] = field(default_factory=list)


@dataclass
class SavedInspection:
    id: str
    created_at: str
    updated_at: str
    status: str
    report_status: str
    report_text: str | None
    report_source: str | None
    report_snapshot_hash: str | None
    images: list[SavedImage] = field(default_factory=list)


class PersistenceAdapter:
    """Thin, replaceable wrapper around a SQLite file.

    Every write happens inside a transaction; ``image_key`` +
    ``inspection_id`` (+ ``detection_index`` for detections) are stable
    primary keys, so saving the same inspection twice updates rows in
    place instead of duplicating them.
    """

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("PRAGMA foreign_keys = ON")
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------
    def save_inspection(self, inspection_id: str | None, images: list[SavedImage]) -> str:
        """Create or update an inspection record. Returns its id."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        inspection_id = inspection_id or f"insp-{uuid.uuid4().hex[:10]}"
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, created_at FROM inspections WHERE id = ?", (inspection_id,)
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE inspections SET updated_at = ? WHERE id = ?", (now, inspection_id)
                )
            else:
                conn.execute(
                    "INSERT INTO inspections (id, created_at, updated_at, status, report_status) "
                    "VALUES (?, ?, ?, 'In Review', 'Not Created')",
                    (inspection_id, now, now),
                )
            for image in images:
                conn.execute(
                    "INSERT INTO images (inspection_id, image_key, name, width, height, "
                    "original_png, annotated_png, inspection_complete) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(inspection_id, image_key) DO UPDATE SET "
                    "name=excluded.name, width=excluded.width, height=excluded.height, "
                    "original_png=excluded.original_png, annotated_png=excluded.annotated_png, "
                    "inspection_complete=excluded.inspection_complete",
                    (
                        inspection_id, image.image_key, image.name, image.width, image.height,
                        image.original_png, image.annotated_png, int(image.inspection_complete),
                    ),
                )
                for idx, det in enumerate(image.detections):
                    conn.execute(
                        "INSERT INTO detections (inspection_id, image_key, detection_index, "
                        "class_id, class_name, confidence, box_xyxy, status, note, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(inspection_id, image_key, detection_index) DO UPDATE SET "
                        "status=excluded.status, note=excluded.note, updated_at=excluded.updated_at",
                        (
                            inspection_id, image.image_key, idx, det["class_id"], det["class_name"],
                            det["confidence"], json.dumps(det["box_xyxy"]),
                            det.get("status", "Pending"), det.get("note", ""), now,
                        ),
                    )
            review_status = self._compute_status(conn, inspection_id)
            conn.execute("UPDATE inspections SET status = ? WHERE id = ?", (review_status, inspection_id))
        return inspection_id

    def update_report(self, inspection_id: str, text: str, source: str, status: str, snapshot_hash: str) -> None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as conn:
            conn.execute(
                "UPDATE inspections SET report_text = ?, report_source = ?, report_status = ?, "
                "report_snapshot_hash = ?, updated_at = ? WHERE id = ?",
                (text, source, status, snapshot_hash, now, inspection_id),
            )

    def delete_inspection(self, inspection_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM detections WHERE inspection_id = ?", (inspection_id,))
            conn.execute("DELETE FROM images WHERE inspection_id = ?", (inspection_id,))
            conn.execute("DELETE FROM inspections WHERE id = ?", (inspection_id,))

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------
    def list_inspections(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM inspections ORDER BY updated_at DESC"
            ).fetchall()
            summaries = []
            for row in rows:
                img_rows = conn.execute(
                    "SELECT image_key FROM images WHERE inspection_id = ?", (row["id"],)
                ).fetchall()
                det_rows = conn.execute(
                    "SELECT class_name, status FROM detections WHERE inspection_id = ?", (row["id"],)
                ).fetchall()
                confirmed_net = sum(1 for d in det_rows if d["status"] == "Confirmed" and d["class_name"].lower() == "net")
                confirmed_rope = sum(1 for d in det_rows if d["status"] == "Confirmed" and d["class_name"].lower() == "rope")
                summaries.append({
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "status": row["status"],
                    "report_status": row["report_status"],
                    "images_processed": len(img_rows),
                    "confirmed_net": confirmed_net,
                    "confirmed_rope": confirmed_rope,
                })
            return summaries

    def load_inspection(self, inspection_id: str) -> SavedInspection | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM inspections WHERE id = ?", (inspection_id,)).fetchone()
            if row is None:
                return None
            image_rows = conn.execute(
                "SELECT * FROM images WHERE inspection_id = ?", (inspection_id,)
            ).fetchall()
            images = []
            for img in image_rows:
                det_rows = conn.execute(
                    "SELECT * FROM detections WHERE inspection_id = ? AND image_key = ? "
                    "ORDER BY detection_index",
                    (inspection_id, img["image_key"]),
                ).fetchall()
                detections = [
                    {
                        "class_id": d["class_id"],
                        "class_name": d["class_name"],
                        "confidence": d["confidence"],
                        "box_xyxy": json.loads(d["box_xyxy"]),
                        "status": d["status"],
                        "note": d["note"],
                    }
                    for d in det_rows
                ]
                images.append(SavedImage(
                    image_key=img["image_key"], name=img["name"], width=img["width"], height=img["height"],
                    original_png=img["original_png"], annotated_png=img["annotated_png"],
                    inspection_complete=bool(img["inspection_complete"]), detections=detections,
                ))
            return SavedInspection(
                id=row["id"], created_at=row["created_at"], updated_at=row["updated_at"],
                status=row["status"], report_status=row["report_status"],
                report_text=row["report_text"], report_source=row["report_source"],
                report_snapshot_hash=row["report_snapshot_hash"], images=images,
            )

    @staticmethod
    def _compute_status(conn: sqlite3.Connection, inspection_id: str) -> str:
        pending = conn.execute(
            "SELECT COUNT(*) FROM detections WHERE inspection_id = ? AND status = 'Pending'",
            (inspection_id,),
        ).fetchone()[0]
        return "In Review" if pending else "Review Complete"
