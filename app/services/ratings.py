from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.constants import DimensionRole, IssueType, RatingRole, RatingStatus, TagFit, TrackStatus
from app.models import IssueMark, Rating, RatingScore, SkipLog, Track, User
from app.services.dimensions import active_dimensions
from app.services.scoring import active_scores_for_role, decide_expert_status, decide_novice_status
from app.services.state_machine import set_track_status
from app.services.validation import ValidationError, parse_score, validate_length


NOVICE_RATABLE_STATUSES = {
    TrackStatus.NOVICE_PENDING.value,
    TrackStatus.NOVICE_SCORING.value,
}

NOVICE_SCREENING_REASON = "管理员触发普通用户初筛"
NOVICE_LOCKED_MESSAGE = "当前歌曲已进入下一阶段，不能修改评分"


class ScreeningOutcome(StrEnum):
    EXPERT_PENDING = "expert_pending"
    REJECTED = "rejected"
    REVIEW_PENDING = "review_pending"
    INSUFFICIENT = "insufficient"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class RatingStats:
    count: int
    average: float | None
    low_count: int


@dataclass(frozen=True)
class RatingProgress:
    total: int
    rated: int
    remaining: int


@dataclass(frozen=True)
class NoviceScreeningResult:
    outcome: ScreeningOutcome
    active_count: int
    old_status: str | None
    new_status: str | None
    message: str


@dataclass
class NoviceScreeningBatchSummary:
    matched_count: int = 0
    processed_count: int = 0
    expert_pending_count: int = 0
    rejected_count: int = 0
    review_pending_count: int = 0
    insufficient_count: int = 0
    skipped_count: int = 0

    def add(self, result: NoviceScreeningResult) -> None:
        if result.outcome == ScreeningOutcome.SKIPPED:
            self.skipped_count += 1
            return
        self.processed_count += 1
        if result.outcome == ScreeningOutcome.EXPERT_PENDING:
            self.expert_pending_count += 1
        elif result.outcome == ScreeningOutcome.REJECTED:
            self.rejected_count += 1
        elif result.outcome == ScreeningOutcome.REVIEW_PENDING:
            self.review_pending_count += 1
        elif result.outcome == ScreeningOutcome.INSUFFICIENT:
            self.insufficient_count += 1

    def as_dict(self) -> dict:
        return {
            "matched_count": self.matched_count,
            "processed_count": self.processed_count,
            "expert_pending_count": self.expert_pending_count,
            "rejected_count": self.rejected_count,
            "review_pending_count": self.review_pending_count,
            "insufficient_count": self.insufficient_count,
            "skipped_count": self.skipped_count,
        }


def submit_novice_rating(
    db: Session,
    *,
    user: User,
    track_id: int,
    score_value: str,
    comment: str | None,
    played_seconds: float,
    max_position_seconds: float,
    submit_elapsed_seconds: float,
    tag_fit: str | None = None,
    tag_fit_comment: str | None = None,
    tags_required: bool = False,
) -> Rating:
    track = _require_track(db, track_id)
    if track.status not in NOVICE_RATABLE_STATUSES:
        raise ValidationError(NOVICE_LOCKED_MESSAGE)

    active_rating = active_rating_for_user(db, track_id, user.id, RatingRole.NOVICE)
    score = parse_score(score_value)
    comment = validate_length(comment, 200, "备注")
    tag_fit, tag_fit_comment = _validate_tag_fit(tag_fit, tag_fit_comment, tags_required=tags_required)
    dimensions = active_dimensions(db, DimensionRole.NOVICE)
    if not dimensions:
        raise ValidationError("缺少普通用户评分维度")

    if active_rating:
        active_rating.status = RatingStatus.SUPERSEDED.value

    rating = Rating(
        track_id=track_id,
        user_id=user.id,
        role=RatingRole.NOVICE.value,
        status=RatingStatus.ACTIVE.value,
        total_score=score,
        comment=comment,
        played_seconds=played_seconds,
        max_position_seconds=max_position_seconds,
        submit_elapsed_seconds=submit_elapsed_seconds,
        tag_fit=tag_fit,
        tag_fit_comment=tag_fit_comment,
    )
    db.add(rating)
    db.flush()
    db.add(
        RatingScore(
            rating_id=rating.id,
            dimension_id=dimensions[0].id,
            dimension_name_snapshot=dimensions[0].name,
            score=score,
        )
    )
    if active_rating:
        active_rating.superseded_by_rating_id = rating.id
    update_novice_collection_status(db, track)
    return rating


def submit_expert_rating(
    db: Session,
    *,
    user: User,
    track_id: int,
    scores_by_dimension: dict[int, str],
    comment: str | None,
    tag_fit: str | None = None,
    tag_fit_comment: str | None = None,
    tags_required: bool = False,
) -> Rating:
    track = _require_track(db, track_id)
    if track.status not in {TrackStatus.EXPERT_PENDING.value, TrackStatus.REVIEW_PENDING.value}:
        raise ValidationError("当前歌曲状态不允许专家评分")
    comment = validate_length(comment, 500, "专家主观评价", min_length=10)
    tag_fit, tag_fit_comment = _validate_tag_fit(tag_fit, tag_fit_comment, tags_required=tags_required)
    dimensions = active_dimensions(db, DimensionRole.EXPERT)
    if not dimensions:
        raise ValidationError("缺少专家评分维度")

    active_rating = active_rating_for_user(db, track_id, user.id, RatingRole.EXPERT)
    if active_rating and track.status in {TrackStatus.APPROVED.value, TrackStatus.REJECTED.value}:
        raise ValidationError("最终状态已确定，不能直接修改专家评分")
    if active_rating:
        active_rating.status = RatingStatus.SUPERSEDED.value

    scores: list[tuple[int, str, float]] = []
    for dimension in dimensions:
        if dimension.id not in scores_by_dimension:
            raise ValidationError(f"缺少评分维度：{dimension.name}")
        score = parse_score(scores_by_dimension[dimension.id])
        scores.append((dimension.id, dimension.name, score))
    total_score = round(sum(score for _, _, score in scores) / len(scores), 2)

    rating = Rating(
        track_id=track_id,
        user_id=user.id,
        role=RatingRole.EXPERT.value,
        status=RatingStatus.ACTIVE.value,
        total_score=total_score,
        comment=comment,
        tag_fit=tag_fit,
        tag_fit_comment=tag_fit_comment,
    )
    db.add(rating)
    db.flush()
    for dimension_id, dimension_name, score in scores:
        db.add(
            RatingScore(
                rating_id=rating.id,
                dimension_id=dimension_id,
                dimension_name_snapshot=dimension_name,
                score=score,
            )
        )
    if active_rating:
        active_rating.superseded_by_rating_id = rating.id

    set_track_status(db, track, decide_expert_status(total_score), source="system", operator_id=user.id, reason="专家评分")
    return rating


def trigger_novice_screening(db: Session, *, track: Track, operator: User) -> NoviceScreeningResult:
    old_status = track.status
    if track.status not in NOVICE_RATABLE_STATUSES:
        return NoviceScreeningResult(
            outcome=ScreeningOutcome.SKIPPED,
            active_count=0,
            old_status=old_status,
            new_status=track.status,
            message="歌曲不在普通用户评分阶段，已跳过",
        )

    scores = active_scores_for_role(db, track.id, RatingRole.NOVICE)
    decision = decide_novice_status(scores)
    if decision.active_count < 3:
        update_novice_collection_status(db, track)
        return NoviceScreeningResult(
            outcome=ScreeningOutcome.INSUFFICIENT,
            active_count=decision.active_count,
            old_status=old_status,
            new_status=track.status,
            message="有效评分人数不足 3，继续收集普通用户评分",
        )

    set_track_status(db, track, decision.status, source="admin", operator_id=operator.id, reason=NOVICE_SCREENING_REASON)
    return NoviceScreeningResult(
        outcome=ScreeningOutcome(decision.status.value),
        active_count=decision.active_count,
        old_status=old_status,
        new_status=track.status,
        message="普通用户初筛已完成",
    )


def trigger_novice_screening_batch(db: Session, *, tracks: list[Track], operator: User) -> NoviceScreeningBatchSummary:
    summary = NoviceScreeningBatchSummary(matched_count=len(tracks))
    for track in tracks:
        summary.add(trigger_novice_screening(db, track=track, operator=operator))
    return summary


def skip_track(
    db: Session,
    *,
    user: User,
    track_id: int,
    issue_type: str,
    comment: str | None,
) -> None:
    if issue_type not in {item.value for item in IssueType}:
        raise ValidationError("跳过原因不合法")
    comment = validate_length(comment, 200, "补充备注")
    _require_track(db, track_id)
    db.add(SkipLog(track_id=track_id, user_id=user.id, issue_type=issue_type, comment=comment))
    db.add(IssueMark(track_id=track_id, user_id=user.id, issue_type=issue_type, source="novice", comment=comment))


def void_rating(db: Session, *, rating_id: int, operator: User, reason: str) -> Rating:
    reason = validate_length(reason, 300, "作废原因", min_length=5)
    rating = db.scalar(select(Rating).options(selectinload(Rating.track)).where(Rating.id == rating_id))
    if not rating or rating.status != RatingStatus.ACTIVE.value:
        raise ValidationError("评分不存在或已不是有效评分")
    rating.status = RatingStatus.VOIDED.value
    rating.void_reason = reason
    track = rating.track
    if rating.role == RatingRole.NOVICE.value:
        update_novice_collection_status(db, track, operator_id=operator.id, reason=reason)
    else:
        set_track_status(db, track, TrackStatus.EXPERT_PENDING, source="admin", operator_id=operator.id, reason=reason)
    return rating


def update_novice_collection_status(
    db: Session,
    track: Track,
    *,
    operator_id: int | None = None,
    reason: str = "普通用户评分更新",
) -> None:
    scores = active_scores_for_role(db, track.id, RatingRole.NOVICE)
    next_status = TrackStatus.NOVICE_SCORING if scores else TrackStatus.NOVICE_PENDING
    if track.status in NOVICE_RATABLE_STATUSES:
        set_track_status(db, track, next_status, source="system", operator_id=operator_id, reason=reason)


def recompute_novice_status(db: Session, track: Track) -> None:
    update_novice_collection_status(db, track)


def novice_stats(db: Session, track_id: int) -> RatingStats:
    return rating_stats(db, track_id, RatingRole.NOVICE)


def expert_stats(db: Session, track_id: int) -> RatingStats:
    return rating_stats(db, track_id, RatingRole.EXPERT)


def novice_progress(db: Session, user: User) -> RatingProgress:
    return rating_progress(db, user=user, role=RatingRole.NOVICE, statuses=NOVICE_RATABLE_STATUSES)


def expert_progress(db: Session, user: User) -> RatingProgress:
    return rating_progress(
        db,
        user=user,
        role=RatingRole.EXPERT,
        statuses={TrackStatus.EXPERT_PENDING.value, TrackStatus.REVIEW_PENDING.value},
    )


def rating_progress(db: Session, *, user: User, role: RatingRole, statuses: set[str]) -> RatingProgress:
    total = db.scalar(select(func.count(Track.id)).where(Track.status.in_(statuses))) or 0
    rated = (
        db.scalar(
            select(func.count(Rating.id))
            .join(Track, Track.id == Rating.track_id)
            .where(
                Track.status.in_(statuses),
                Rating.user_id == user.id,
                Rating.role == role.value,
                Rating.status == RatingStatus.ACTIVE.value,
            )
        )
        or 0
    )
    return RatingProgress(total=total, rated=rated, remaining=max(total - rated, 0))


def rating_stats(db: Session, track_id: int, role: RatingRole) -> RatingStats:
    scores = active_scores_for_role(db, track_id, role)
    if not scores:
        return RatingStats(0, None, 0)
    return RatingStats(len(scores), round(sum(scores) / len(scores), 2), sum(1 for score in scores if score <= 3.0))


def expert_active_rating(db: Session, track_id: int, user_id: int | None = None) -> Rating | None:
    query = select(Rating).options(selectinload(Rating.scores)).where(
        Rating.track_id == track_id,
        Rating.role == RatingRole.EXPERT.value,
        Rating.status == RatingStatus.ACTIVE.value,
    )
    if user_id is not None:
        query = query.where(Rating.user_id == user_id)
    return db.scalar(query.order_by(Rating.created_at.desc()))


def active_rating_for_user(db: Session, track_id: int, user_id: int, role: RatingRole) -> Rating | None:
    return db.scalar(
        select(Rating).where(
            Rating.track_id == track_id,
            Rating.user_id == user_id,
            Rating.role == role.value,
            Rating.status == RatingStatus.ACTIVE.value,
        )
    )


def tag_fit_stats(db: Session, track_id: int, role: RatingRole = RatingRole.NOVICE) -> dict[str, int]:
    counts = {item.value: 0 for item in TagFit}
    ratings = db.scalars(
        select(Rating).where(
            Rating.track_id == track_id,
            Rating.role == role.value,
            Rating.status == RatingStatus.ACTIVE.value,
        )
    ).all()
    for rating in ratings:
        if rating.tag_fit in counts:
            counts[rating.tag_fit] += 1
    return counts


def can_submit_novice_rating(track: Track | None) -> bool:
    return bool(track and track.status in NOVICE_RATABLE_STATUSES)


def _validate_tag_fit(tag_fit: str | None, comment: str | None, *, tags_required: bool) -> tuple[str | None, str | None]:
    comment = validate_length(comment, 200, "标签符合度备注")
    if not tags_required:
        return None, None
    if tag_fit not in {item.value for item in TagFit}:
        raise ValidationError("请选择标签符合度")
    return tag_fit, comment


def _require_track(db: Session, track_id: int) -> Track:
    track = db.get(Track, track_id)
    if not track:
        raise ValidationError("歌曲不存在")
    return track
