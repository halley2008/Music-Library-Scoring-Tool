from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import TrackStatus, UserRole
from app.database import get_db
from app.models import Track, User
from app.services.auth import require_role
from app.services.import_export import export_tracks_csv, export_tracks_xlsx


router = APIRouter(prefix="/admin/export")


@router.get("/tracks.csv")
def export_csv(
    status: str | None = None,
    keyword: str | None = None,
    scope: str | None = None,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    tracks = _export_tracks(db, status=status, keyword=keyword, scope=scope)
    content = export_tracks_csv(db, tracks)
    return Response(content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="tracks.csv"'})


@router.get("/tracks.xlsx")
def export_xlsx(
    status: str | None = None,
    keyword: str | None = None,
    scope: str | None = None,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    tracks = _export_tracks(db, status=status, keyword=keyword, scope=scope)
    content = export_tracks_xlsx(db, tracks)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="tracks.xlsx"'},
    )


def _export_tracks(db: Session, status: str | None, keyword: str | None = None, scope: str | None = None) -> list[Track]:
    query = select(Track)
    status = (status or "").strip()
    keyword = (keyword or "").strip()
    is_filtered_export = scope == "filtered"
    if status:
        query = query.where(Track.status == status)
    elif not is_filtered_export:
        query = query.where(Track.status == TrackStatus.APPROVED.value)
    if keyword:
        like = f"%{keyword}%"
        query = query.where(
            Track.display_code.like(like)
            | Track.relative_path.like(like)
            | Track.title.like(like)
            | Track.artist.like(like)
        )
    return list(db.scalars(query.order_by(Track.id)))
