from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.constants import DimensionRole, RatingRole, RatingStatus, TagFit, TrackStatus, UserRole
from app.database import get_db
from app.models import Rating, Track, User
from app.services.auth import ensure_csrf_token, require_role, validate_csrf
from app.services.dimensions import active_dimensions
from app.services.music_tags import tags_for_track
from app.services.ratings import expert_active_rating, expert_progress, submit_expert_rating
from app.services.validation import ValidationError
from app.web import templates


router = APIRouter(prefix="/expert")


@router.get("/tracks")
def expert_tracks(request: Request, user: User = Depends(require_role(UserRole.EXPERT)), db: Session = Depends(get_db)):
    tracks = db.scalars(
        select(Track)
        .where(Track.status.in_([TrackStatus.EXPERT_PENDING.value, TrackStatus.REVIEW_PENDING.value]))
        .order_by(Track.updated_at.desc())
    ).all()
    return templates.TemplateResponse(
        "expert/tracks.html",
        {"request": request, "tracks": tracks, "user": user, "progress": expert_progress(db, user)},
    )


@router.get("/tracks/{track_id}")
def expert_track_detail(
    request: Request,
    track_id: int,
    user: User = Depends(require_role(UserRole.EXPERT)),
    db: Session = Depends(get_db),
):
    track = db.get(Track, track_id)
    dimensions = active_dimensions(db, DimensionRole.EXPERT)
    rating = expert_active_rating(db, track_id, user.id)
    score_values = {score.dimension_id: score.score for score in rating.scores} if rating else {}
    return templates.TemplateResponse(
        "expert/detail.html",
        {
            "request": request,
            "track": track,
            "dimensions": dimensions,
            "rating": rating,
            "score_values": score_values,
            "progress": expert_progress(db, user),
            "track_tags": tags_for_track(track),
            "tag_fit_options": list(TagFit),
            "csrf_token": ensure_csrf_token(request),
            "error": None,
        },
    )


@router.post("/tracks/{track_id}/ratings")
async def expert_submit(
    request: Request,
    track_id: int,
    csrf_token: str | None = Form(None),
    comment: str | None = Form(None),
    tag_fit: str | None = Form(None),
    tag_fit_comment: str | None = Form(None),
    user: User = Depends(require_role(UserRole.EXPERT)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    form = await request.form()
    scores = {
        int(key.removeprefix("dimension_")): str(value)
        for key, value in form.items()
        if key.startswith("dimension_")
    }
    track = db.get(Track, track_id)
    track_tags = tags_for_track(track)
    try:
        submit_expert_rating(
            db,
            user=user,
            track_id=track_id,
            scores_by_dimension=scores,
            comment=comment,
            tag_fit=tag_fit,
            tag_fit_comment=tag_fit_comment,
            tags_required=track_tags.has_tags,
        )
        db.commit()
        return RedirectResponse("/expert/results", status_code=303)
    except ValidationError as exc:
        db.rollback()
        dimensions = active_dimensions(db, DimensionRole.EXPERT)
        return templates.TemplateResponse(
            "expert/detail.html",
            {
                "request": request,
                "track": track,
                "dimensions": dimensions,
                "rating": None,
                "score_values": {},
                "progress": expert_progress(db, user),
                "track_tags": track_tags,
                "tag_fit_options": list(TagFit),
                "csrf_token": ensure_csrf_token(request),
                "error": str(exc),
            },
            status_code=400,
        )


@router.get("/results")
def expert_results(request: Request, user: User = Depends(require_role(UserRole.EXPERT)), db: Session = Depends(get_db)):
    ratings = db.scalars(
        select(Rating)
        .options(selectinload(Rating.track), selectinload(Rating.scores))
        .where(
            Rating.user_id == user.id,
            Rating.role == RatingRole.EXPERT.value,
            Rating.status == RatingStatus.ACTIVE.value,
        )
        .order_by(Rating.created_at.desc())
    ).all()
    return templates.TemplateResponse("expert/results.html", {"request": request, "ratings": ratings})
