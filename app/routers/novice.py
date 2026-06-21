from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.constants import RatingRole, RatingStatus, TagFit, TrackStatus, UserRole
from app.database import get_db
from app.models import Rating, Track, User
from app.services.auth import ensure_csrf_token, require_role, validate_csrf
from app.services.music_tags import tags_for_track
from app.services.ratings import (
    active_rating_for_user,
    can_submit_novice_rating,
    novice_progress,
    skip_track,
    submit_novice_rating,
)
from app.services.validation import ValidationError
from app.web import templates


router = APIRouter(prefix="/novice")

MOS_SCORE_GUIDE = [
    ("1 分", "明显不适合，听感差或问题严重，不建议进入曲库。"),
    ("2 分", "整体偏弱，有明显短板，通常不建议使用。"),
    ("3 分", "基本可听但普通，缺少亮点，是否使用需要谨慎。"),
    ("4 分", "整体好听且完成度较高，适合进入进一步评审。"),
    ("5 分", "非常出色，记忆点强，明显适合进入曲库。"),
]

NEXT_STAGE_MESSAGE = "当前歌曲已进入下一阶段，不能修改评分"


@router.get("/rate")
def rate_page(
    request: Request,
    user: User = Depends(require_role(UserRole.NOVICE)),
    db: Session = Depends(get_db),
):
    track = _next_track_for_user(db, user)
    return templates.TemplateResponse(
        "novice/rate.html",
        _rating_context(
            request=request,
            db=db,
            user=user,
            track=track,
            mode="new",
            current_rating=None,
            error=None,
            unavailable_reason=None,
            return_to="/novice/rate",
        ),
    )


@router.get("/history")
def history_page(
    request: Request,
    user: User = Depends(require_role(UserRole.NOVICE)),
    db: Session = Depends(get_db),
):
    ratings = db.scalars(
        select(Rating)
        .options(selectinload(Rating.track))
        .where(
            Rating.user_id == user.id,
            Rating.role == RatingRole.NOVICE.value,
            Rating.status == RatingStatus.ACTIVE.value,
        )
        .order_by(Rating.updated_at.desc(), Rating.id.desc())
    ).all()
    rows = [
        {
            "rating": rating,
            "track": rating.track,
            "can_modify": can_submit_novice_rating(rating.track),
            "unavailable_reason": None if can_submit_novice_rating(rating.track) else NEXT_STAGE_MESSAGE,
        }
        for rating in ratings
    ]
    return templates.TemplateResponse(
        "novice/history.html",
        {
            "request": request,
            "user": user,
            "rows": rows,
            "rated_count": len(rows),
        },
    )


@router.get("/tracks/{track_id}/rerate")
def modify_rating_page(
    request: Request,
    track_id: int,
    user: User = Depends(require_role(UserRole.NOVICE)),
    db: Session = Depends(get_db),
):
    track = db.get(Track, track_id)
    current_rating = active_rating_for_user(db, track_id, user.id, RatingRole.NOVICE) if track else None
    unavailable_reason = None
    if not current_rating:
        unavailable_reason = "当前账号没有这首歌的有效评分记录"
    elif not can_submit_novice_rating(track):
        unavailable_reason = NEXT_STAGE_MESSAGE
    return templates.TemplateResponse(
        "novice/rate.html",
        _rating_context(
            request=request,
            db=db,
            user=user,
            track=track,
            mode="modify",
            current_rating=current_rating,
            error=None,
            unavailable_reason=unavailable_reason,
            return_to="/novice/history",
        ),
        status_code=400 if unavailable_reason else 200,
    )


@router.post("/ratings")
def submit_rating(
    request: Request,
    track_id: int = Form(...),
    score: str = Form(...),
    comment: str | None = Form(None),
    tag_fit: str | None = Form(None),
    tag_fit_comment: str | None = Form(None),
    played_seconds: float = Form(0),
    max_position_seconds: float = Form(0),
    submit_elapsed_seconds: float = Form(0),
    return_to: str = Form("/novice/rate"),
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.NOVICE)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    track = db.get(Track, track_id)
    track_tags = tags_for_track(track)
    try:
        submit_novice_rating(
            db,
            user=user,
            track_id=track_id,
            score_value=score,
            comment=comment,
            played_seconds=played_seconds,
            max_position_seconds=max_position_seconds,
            submit_elapsed_seconds=submit_elapsed_seconds,
            tag_fit=tag_fit,
            tag_fit_comment=tag_fit_comment,
            tags_required=track_tags.has_tags,
        )
        db.commit()
        return RedirectResponse(_safe_return_to(return_to), status_code=303)
    except ValidationError as exc:
        db.rollback()
        current_rating = active_rating_for_user(db, track_id, user.id, RatingRole.NOVICE) if track else None
        mode = "modify" if return_to == "/novice/history" else "new"
        return templates.TemplateResponse(
            "novice/rate.html",
            _rating_context(
                request=request,
                db=db,
                user=user,
                track=track,
                mode=mode,
                current_rating=current_rating,
                error=str(exc),
                unavailable_reason=None,
                return_to=_safe_return_to(return_to),
            ),
            status_code=400,
        )


@router.post("/skips")
def skip(
    request: Request,
    track_id: int = Form(...),
    issue_type: str = Form(...),
    comment: str | None = Form(None),
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.NOVICE)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    try:
        skip_track(db, user=user, track_id=track_id, issue_type=issue_type, comment=comment)
        db.commit()
    except ValidationError:
        db.rollback()
    return RedirectResponse("/novice/rate", status_code=303)


def _rating_context(
    *,
    request: Request,
    db: Session,
    user: User,
    track: Track | None,
    mode: str,
    current_rating: Rating | None,
    error: str | None,
    unavailable_reason: str | None,
    return_to: str,
) -> dict:
    rated_count = db.scalar(
        select(func.count(Rating.id)).where(
            Rating.user_id == user.id,
            Rating.role == RatingRole.NOVICE.value,
            Rating.status == RatingStatus.ACTIVE.value,
        )
    )
    return {
        "request": request,
        "user": user,
        "track": track,
        "mode": mode,
        "current_rating": current_rating,
        "rated_count": rated_count or 0,
        "progress": novice_progress(db, user),
        "csrf_token": ensure_csrf_token(request),
        "error": error,
        "unavailable_reason": unavailable_reason,
        "return_to": return_to,
        "score_guide": MOS_SCORE_GUIDE,
        "tag_fit_options": list(TagFit),
        "track_tags": tags_for_track(track),
        "can_rate": can_submit_novice_rating(track) and not unavailable_reason,
    }


def _next_track_for_user(db: Session, user: User) -> Track | None:
    active_count = (
        select(func.count(Rating.id))
        .where(
            Rating.track_id == Track.id,
            Rating.role == RatingRole.NOVICE.value,
            Rating.status == RatingStatus.ACTIVE.value,
        )
        .correlate(Track)
        .scalar_subquery()
    )
    already_rated = select(Rating.id).where(
        Rating.track_id == Track.id,
        Rating.user_id == user.id,
        Rating.role == RatingRole.NOVICE.value,
        Rating.status == RatingStatus.ACTIVE.value,
    )
    return db.scalar(
        select(Track)
        .where(
            Track.status.in_([TrackStatus.NOVICE_PENDING.value, TrackStatus.NOVICE_SCORING.value]),
            ~already_rated.exists(),
        )
        .order_by(active_count, Track.id)
        .limit(1)
    )


def _safe_return_to(return_to: str) -> str:
    return return_to if return_to in {"/novice/rate", "/novice/history"} else "/novice/rate"
