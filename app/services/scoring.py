from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import RatingRole, RatingStatus, TrackStatus
from app.models import Rating


@dataclass(frozen=True)
class NoviceDecision:
    status: TrackStatus
    average_score: float | None
    active_count: int
    high_count: int
    low_count: int


def decide_novice_status(scores: list[float]) -> NoviceDecision:
    active_count = len(scores)
    if active_count < 3:
        status = TrackStatus.NOVICE_SCORING if active_count else TrackStatus.NOVICE_PENDING
        return NoviceDecision(status, None, active_count, 0, 0)

    average = round(sum(scores) / active_count, 2)
    high_count = sum(1 for score in scores if score >= 4.0)
    low_count = sum(1 for score in scores if score <= 3.0)

    if average >= 4.0 and high_count >= 2 and low_count <= 1:
        status = TrackStatus.EXPERT_PENDING
    elif average < 3.0 and low_count >= 2:
        status = TrackStatus.REJECTED
    else:
        status = TrackStatus.REVIEW_PENDING
    return NoviceDecision(status, average, active_count, high_count, low_count)


def decide_expert_status(total_score: float) -> TrackStatus:
    if total_score >= 4.0:
        return TrackStatus.APPROVED
    if total_score >= 3.5:
        return TrackStatus.REVIEW_PENDING
    return TrackStatus.REJECTED


def active_scores_for_role(db: Session, track_id: int, role: RatingRole) -> list[float]:
    ratings = db.scalars(
        select(Rating).where(
            Rating.track_id == track_id,
            Rating.role == role.value,
            Rating.status == RatingStatus.ACTIVE.value,
        )
    ).all()
    return [float(rating.total_score) for rating in ratings if rating.total_score is not None]


def average(scores: list[float]) -> float | None:
    if not scores:
        return None
    return round(sum(scores) / len(scores), 2)
