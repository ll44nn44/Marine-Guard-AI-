"""CSV/JSON export of session detection and review records.

Separate from page layout: views call these functions and hand the
returned bytes/str to ``st.download_button``. No file is written to
disk as a side effect; everything happens in memory for the current
session.
"""
from __future__ import annotations

import csv
import io
import json

from state.schemas import ReportPayload, ReviewStatus


REVIEW_CSV_FIELDS = [
    "image_key",
    "image_name",
    "detection_index",
    "class_id",
    "class_name",
    "confidence",
    "box_xyxy",
    "status",
    "reviewer_note",
    "updated_at",
]


def review_records_to_csv(records: list[dict]) -> str:
    """Return a CSV string of detection + review records.

    Pending, confirmed and rejected records are all included, each
    carrying its own ``status`` column so a reader can tell them apart
    without guessing from counts alone.
    """
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=REVIEW_CSV_FIELDS)
    writer.writeheader()
    for record in records:
        row = {field: record.get(field, "") for field in REVIEW_CSV_FIELDS}
        row["box_xyxy"] = json.dumps(record.get("box_xyxy", []))
        writer.writerow(row)
    return buffer.getvalue()


def build_report_payload(
    inspection_id: str,
    inspection_date: str,
    images_processed: int,
    images_reviewed_complete: int,
    review_records: list[dict],
    model_identification: dict,
    model_limitations: list[str],
) -> ReportPayload:
    """Assemble a ``ReportPayload`` from session-derived values only.

    Confirmed counts come exclusively from records whose status is
    Confirmed; a raw model prediction is never counted as verified.
    """
    confirmed_net = sum(
        1
        for r in review_records
        if r["status"] == ReviewStatus.CONFIRMED.value and r["class_name"].strip().lower() == "net"
    )
    confirmed_rope = sum(
        1
        for r in review_records
        if r["status"] == ReviewStatus.CONFIRMED.value and r["class_name"].strip().lower() == "rope"
    )
    rejected = sum(1 for r in review_records if r["status"] == ReviewStatus.REJECTED.value)
    pending = sum(1 for r in review_records if r["status"] == ReviewStatus.PENDING.value)
    notes = [r["reviewer_note"] for r in review_records if r.get("reviewer_note")]

    return ReportPayload(
        inspection_id=inspection_id,
        inspection_date=inspection_date,
        images_processed=images_processed,
        images_reviewed_complete=images_reviewed_complete,
        confirmed_net=confirmed_net,
        confirmed_rope=confirmed_rope,
        rejected_candidates=rejected,
        pending_candidates=pending,
        reviewer_notes=notes,
        model_identification=model_identification,
        model_limitations=model_limitations,
    )
