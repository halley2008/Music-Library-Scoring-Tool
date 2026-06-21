from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.constants import TrackStatus, UserRole
from app.database import get_db
from app.models import Batch, ScanLog, Track, User
from app.services.auth import ensure_csrf_token, require_role, validate_csrf
from app.services.backup import create_backup
from app.services.scanning import scan_audio_library
from app.web import templates


router = APIRouter(prefix="/admin")


@router.get("")
def dashboard(request: Request, user: User = Depends(require_role(UserRole.ADMIN)), db: Session = Depends(get_db)):
    counts = {
        status.value: db.scalar(select(func.count(Track.id)).where(Track.status == status.value)) or 0
        for status in TrackStatus
    }
    total = db.scalar(select(func.count(Track.id))) or 0
    last_scan = db.scalar(select(ScanLog).order_by(ScanLog.created_at.desc()).limit(1))
    return templates.TemplateResponse(
        "admin/dashboard.html",
        {
            "request": request,
            "user": user,
            "counts": counts,
            "total": total,
            "last_scan": last_scan,
            "audio_dir": settings.paths.audio_library_dir,
            "audio_dir_exists": settings.paths.audio_library_dir.exists(),
            "csrf_token": ensure_csrf_token(request),
        },
    )


@router.post("/tracks/scan")
def scan(
    request: Request,
    batch_id: int | None = Form(None),
    new_batch_name: str | None = Form(None),
    batch_note: str | None = Form(None),
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    result = scan_audio_library(
        db,
        operator=user,
        batch_id=batch_id,
        create_batch_name=new_batch_name,
        batch_note=batch_note,
    )
    return RedirectResponse(f"/admin?scan_log_id={result.scan_log_id}", status_code=303)


@router.post("/backups")
def backup(
    request: Request,
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    path = create_backup(db, user)
    db.commit()
    return FileResponse(path, filename=path.name, media_type="application/zip")
