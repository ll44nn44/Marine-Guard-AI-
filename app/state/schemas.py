"""Typed schemas for review records and reporting payloads.

These describe the integration contract between this UI layer and the
rest of the MarineGuard AI project. See
``docs/UI_INTEGRATION_CONTRACT.md`` for the documented version of the
same schemas.

``Detection`` mirrors the dict shape already returned by
``app.inference.predict`` (class_id, class_name, confidence, box_xyxy).
It is defined here only for documentation/typing; the inference module
itself is never imported from this file to avoid a circular import.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TypedDict


class Detection(TypedDict):
    """Shape returned by ``app.inference.predict`` for one candidate box."""

    class_id: int
    class_name: str
    confidence: float
    box_xyxy: list[float]


class ReviewStatus(str, Enum):
    """Human-review decision for one AI candidate detection."""

    PENDING = "Pending"
    CONFIRMED = "Confirmed"
    REJECTED = "Rejected"


class ReportStatus(str, Enum):
    """Lifecycle state of the report shown on the Reports page."""

    NOT_CREATED = "Not Created"
    DRAFT = "Draft"
    APPROVED = "Approved"


class InspectionStatus(str, Enum):
    """Lifecycle state of a saved inspection record (Inspection History)."""

    IN_REVIEW = "In Review"
    REVIEW_COMPLETE = "Review Complete"


@dataclass
class ReviewRecord:
    """One reviewer decision, kept separate from the raw model prediction.

    ``image_key`` + ``detection_index`` together form a stable identifier
    so repeated Streamlit reruns update the same record instead of
    creating duplicates.
    """

    image_key: str
    image_name: str
    detection_index: int
    class_id: int
    class_name: str
    confidence: float
    box_xyxy: list[float]
    status: str = ReviewStatus.PENDING.value
    reviewer_note: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict:
        return {
            "image_key": self.image_key,
            "image_name": self.image_name,
            "detection_index": self.detection_index,
            "class_id": self.class_id,
            "class_name": self.class_name,
            "confidence": self.confidence,
            "box_xyxy": self.box_xyxy,
            "status": self.status,
            "reviewer_note": self.reviewer_note,
            "updated_at": self.updated_at,
        }


@dataclass
class ProcessedImage:
    """Session-only record of one uploaded image that reached inference."""

    image_key: str
    name: str
    width: int
    height: int
    detection_count: int
    net_count: int
    rope_count: int
    status: str = "ok"
    error: str = ""
    inspection_complete: bool = False


@dataclass
class ReportPayload:
    """Structured, human-verified inspection data for the reporting adapter.

    Contains no raw image bytes and no reviewer-identifying contact
    information by default, per the reporting-integration boundary.
    """

    inspection_id: str
    inspection_date: str
    images_processed: int
    images_reviewed_complete: int
    confirmed_net: int
    confirmed_rope: int
    rejected_candidates: int
    pending_candidates: int
    reviewer_notes: list[str] = field(default_factory=list)
    model_identification: dict = field(default_factory=dict)
    model_limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "inspection_id": self.inspection_id,
            "inspection_date": self.inspection_date,
            "images_processed": self.images_processed,
            "images_reviewed_complete": self.images_reviewed_complete,
            "confirmed_net": self.confirmed_net,
            "confirmed_rope": self.confirmed_rope,
            "rejected_candidates": self.rejected_candidates,
            "pending_candidates": self.pending_candidates,
            "reviewer_notes": self.reviewer_notes,
            "model_identification": self.model_identification,
            "model_limitations": self.model_limitations,
        }
