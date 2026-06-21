from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import UserRole
from app.database import get_db
from app.models import User
from app.services.auth import ensure_csrf_token, hash_password, require_role, validate_csrf
from app.web import templates


router = APIRouter(prefix="/admin")


@router.get("/users")
def users_page(request: Request, user: User = Depends(require_role(UserRole.ADMIN)), db: Session = Depends(get_db)):
    users = db.scalars(select(User).order_by(User.role, User.username)).all()
    return templates.TemplateResponse(
        "admin/users.html",
        {"request": request, "users": users, "roles": list(UserRole), "csrf_token": ensure_csrf_token(request)},
    )


@router.post("/users")
def create_user(
    request: Request,
    username: str = Form(...),
    role: str = Form(...),
    password: str | None = Form(None),
    is_active: str | None = Form(None),
    csrf_token: str | None = Form(None),
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    if role in {item.value for item in UserRole} and username.strip():
        user = User(username=username.strip(), role=role, is_active=is_active == "on")
        if role in {UserRole.ADMIN.value, UserRole.EXPERT.value} and password:
            user.password_hash = hash_password(password)
        db.add(user)
        db.commit()
    return RedirectResponse("/admin/users", status_code=303)


@router.post("/users/{user_id}")
def update_user(
    request: Request,
    user_id: int,
    role: str = Form(...),
    is_active: str | None = Form(None),
    csrf_token: str | None = Form(None),
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    user = db.get(User, user_id)
    if user and role in {item.value for item in UserRole}:
        user.role = role
        user.is_active = is_active == "on"
        db.commit()
    return RedirectResponse("/admin/users", status_code=303)


@router.post("/users/{user_id}/password")
def reset_password(
    request: Request,
    user_id: int,
    password: str = Form(...),
    csrf_token: str | None = Form(None),
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    user = db.get(User, user_id)
    if user and user.role in {UserRole.ADMIN.value, UserRole.EXPERT.value}:
        user.password_hash = hash_password(password)
        db.commit()
    return RedirectResponse("/admin/users", status_code=303)
