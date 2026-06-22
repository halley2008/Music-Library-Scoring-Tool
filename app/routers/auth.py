from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.auth import login_novice, login_password_user, set_session
from app.web import templates


router = APIRouter()


@router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login/novice")
def novice_login(request: Request, username: str = Form(...), db: Session = Depends(get_db)):
    try:
        user = login_novice(db, username)
        db.commit()
        set_session(request, user)
        return RedirectResponse("/novice/rate", status_code=303)
    except ValueError as exc:
        db.rollback()
        return templates.TemplateResponse("login.html", {"request": request, "error": str(exc)}, status_code=400)


@router.post("/login/password")
def password_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        user = login_password_user(db, username, password)
        set_session(request, user)
        target = "/admin" if user.role == "admin" else "/expert/tracks"
        return RedirectResponse(target, status_code=303)
    except ValueError as exc:
        return templates.TemplateResponse("login.html", {"request": request, "error": str(exc)}, status_code=400)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
