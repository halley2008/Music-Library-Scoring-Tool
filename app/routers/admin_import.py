from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import UserRole
from app.database import get_db
from app.models import MetadataImport, User
from app.services.auth import ensure_csrf_token, require_role, validate_csrf
from app.services.import_export import create_metadata_template_bytes, import_metadata
from app.web import templates


router = APIRouter(prefix="/admin")


@router.get("/import")
def import_page(request: Request, user: User = Depends(require_role(UserRole.ADMIN)), db: Session = Depends(get_db)):
    imports = db.scalars(select(MetadataImport).order_by(MetadataImport.created_at.desc()).limit(20)).all()
    return templates.TemplateResponse(
        "admin/import.html",
        {"request": request, "imports": imports, "csrf_token": ensure_csrf_token(request), "result": None},
    )


@router.post("/import")
async def upload_import(
    request: Request,
    file: UploadFile = File(...),
    batch_id: int | None = Form(None),
    csrf_token: str | None = Form(None),
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    content = await file.read()
    result = import_metadata(db, filename=file.filename or "metadata", content=content, operator=user, batch_id=batch_id)
    db.commit()
    imports = db.scalars(select(MetadataImport).order_by(MetadataImport.created_at.desc()).limit(20)).all()
    return templates.TemplateResponse(
        "admin/import.html",
        {"request": request, "imports": imports, "csrf_token": ensure_csrf_token(request), "result": result},
    )


@router.get("/import/template")
def template_download():
    content = create_metadata_template_bytes()
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="metadata_import_template.xlsx"'},
    )
