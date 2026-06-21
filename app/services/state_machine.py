from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.constants import TrackStatus
from app.models import StateAuditLog, Track


TERMINAL_STATUSES = {
    TrackStatus.APPROVED.value,
    TrackStatus.REJECTED.value,
    TrackStatus.REVIEW_PENDING.value,
    TrackStatus.EXPERT_PENDING.value,
}


def set_track_status(
    db: Session,
    track: Track,
    new_status: TrackStatus | str,
    *,
    source: str,
    operator_id: int | None = None,
    reason: str | None = None,
    note: str | None = None,
) -> None:
    status_value = new_status.value if isinstance(new_status, TrackStatus) else new_status
    old_status = track.status
    if old_status == status_value:
        return

    track.status = status_value
    track.system_suggested_status = status_value if source == "system" else track.system_suggested_status
    now = datetime.utcnow()
    if status_value in {TrackStatus.APPROVED.value, TrackStatus.REJECTED.value}:
        track.finalized_at = now
    if status_value == TrackStatus.APPROVED.value:
        track.approved_at = now

    db.add(
        StateAuditLog(
            track_id=track.id,
            operator_id=operator_id,
            old_status=old_status,
            new_status=status_value,
            source=source,
            reason=reason,
            note=note,
        )
    )


def is_novice_playable(status: str) -> bool:
    return status in {TrackStatus.NOVICE_PENDING.value, TrackStatus.NOVICE_SCORING.value}


def is_expert_playable(status: str) -> bool:
    return status in {
        TrackStatus.EXPERT_PENDING.value,
        TrackStatus.REVIEW_PENDING.value,
        TrackStatus.APPROVED.value,
        TrackStatus.REJECTED.value,
    }
