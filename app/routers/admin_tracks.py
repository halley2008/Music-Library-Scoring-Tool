from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.constants import IssueType, RatingStatus, TrackStatus, UserRole
from app.database import get_db
from app.models import IssueMark, Rating, StateAuditLog, Track, User
from app.services.auth import ensure_csrf_token, require_role, validate_csrf
from app.services.music_tags import tags_for_track
from app.services.ratings import (
    NOVICE_RATABLE_STATUSES,
    expert_stats,
    novice_stats,
    trigger_novice_screening,
    trigger_novice_screening_batch,
    void_rating,
)
from app.services.state_machine import set_track_status
from app.services.validation import ValidationError, validate_length
from app.web import templates


router = APIRouter(prefix="/admin")


@router.get("/tracks")
def tracks(
    request: Request,
    status: str | None = None,
    keyword: str | None = None,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    query = _track_query(status, keyword)
    tracks = db.scalars(query.order_by(Track.updated_at.desc()).limit(200)).all()
    rows = [_build_track_row(db, track) for track in tracks]
    return templates.TemplateResponse(
        "admin/tracks.html",
        {
            "request": request,
            "tracks": rows,
            "status": status or "",
            "keyword": keyword or "",
            "statuses": list(TrackStatus),
            "csrf_token": ensure_csrf_token(request),
            "screening_summary": request.session.pop("novice_screening_summary", None),
        },
    )


@router.post("/tracks/novice-screening")
def batch_novice_screening(
    request: Request,
    status: str | None = Form(None),
    keyword: str | None = Form(None),
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    tracks = db.scalars(_track_query(status, keyword).order_by(Track.updated_at.desc())).all()
    summary = trigger_novice_screening_batch(db, tracks=tracks, operator=user)
    db.commit()
    request.session["novice_screening_summary"] = summary.as_dict()
    return RedirectResponse(_tracks_url(status, keyword), status_code=303)


@router.get("/tracks/{track_id}")
def track_detail(
    request: Request,
    track_id: int,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    track = db.get(Track, track_id)
    ratings = db.scalars(
        select(Rating)
        .options(selectinload(Rating.user), selectinload(Rating.scores))
        .where(Rating.track_id == track_id)
        .order_by(Rating.created_at.desc())
    ).all()
    issues = db.scalars(select(IssueMark).where(IssueMark.track_id == track_id).order_by(IssueMark.created_at.desc())).all()
    audits = db.scalars(
        select(StateAuditLog).where(StateAuditLog.track_id == track_id).order_by(StateAuditLog.created_at.desc())
    ).all()
    return templates.TemplateResponse(
        "admin/track_detail.html",
        {
            "request": request,
            "track": track,
            "track_tags": tags_for_track(track),
            "ratings": ratings,
            "issues": issues,
            "audits": audits,
            "novice_stats": novice_stats(db, track_id),
            "statuses": list(TrackStatus),
            "csrf_token": ensure_csrf_token(request),
            "can_trigger_novice_screening": bool(track and track.status in NOVICE_RATABLE_STATUSES),
            "screening_result": request.session.pop("novice_screening_result", None),
        },
    )


@router.post("/tracks/{track_id}/novice-screening")
def single_novice_screening(
    request: Request,
    track_id: int,
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    track = db.get(Track, track_id)
    if track:
        result = trigger_novice_screening(db, track=track, operator=user)
        db.commit()
        request.session["novice_screening_result"] = {
            "outcome": result.outcome.value,
            "active_count": result.active_count,
            "old_status": result.old_status,
            "new_status": result.new_status,
            "message": result.message,
        }
    return RedirectResponse(f"/admin/tracks/{track_id}", status_code=303)


@router.post("/tracks/{track_id}/state")
def change_state(
    request: Request,
    track_id: int,
    new_status: str = Form(...),
    reason: str | None = Form(None),
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    track = db.get(Track, track_id)
    if track and new_status in {status.value for status in TrackStatus}:
        reason = validate_length(reason, 300, "操作原因", min_length=5)
        set_track_status(db, track, new_status, source="admin", operator_id=user.id, reason=reason)
        db.commit()
    return RedirectResponse(f"/admin/tracks/{track_id}", status_code=303)


@router.post("/ratings/{rating_id}/void")
def void(
    request: Request,
    rating_id: int,
    reason: str = Form(...),
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    try:
        rating = void_rating(db, rating_id=rating_id, operator=user, reason=reason)
        track_id = rating.track_id
        db.commit()
    except ValidationError:
        db.rollback()
        track_id = 0
    return RedirectResponse(f"/admin/tracks/{track_id}" if track_id else "/admin/tracks", status_code=303)


@router.post("/tracks/{track_id}/issues")
def add_issue(
    request: Request,
    track_id: int,
    issue_type: str = Form(...),
    comment: str | None = Form(None),
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    if issue_type in {item.value for item in IssueType}:
        db.add(IssueMark(track_id=track_id, user_id=user.id, issue_type=issue_type, source="admin", comment=comment))
        db.commit()
    return RedirectResponse(f"/admin/tracks/{track_id}", status_code=303)


def _track_query(status: str | None, keyword: str | None):
    query = select(Track)
    if status:
        query = query.where(Track.status == status)
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.where(
            Track.display_code.like(like)
            | Track.relative_path.like(like)
            | Track.title.like(like)
            | Track.artist.like(like)
        )
    return query


def _tracks_url(status: str | None, keyword: str | None) -> str:
    params = {key: value for key, value in {"status": status or "", "keyword": keyword or ""}.items() if value}
    return f"/admin/tracks?{urlencode(params)}" if params else "/admin/tracks"


def _build_track_row(db: Session, track: Track) -> dict:
    novice = novice_stats(db, track.id)
    expert = expert_stats(db, track.id)
    return {
        "track": track,
        "novice_count": novice.count,
        "novice_average": novice.average,
        "expert_count": expert.count,
        "expert_average": expert.average,
    }
