from __future__ import annotations

import secrets
from typing import Callable

from fastapi import Depends, HTTPException, Request, status
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import UserRole
from app.database import get_db
from app.models import User


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def validate_password_policy(password: str) -> None:
    if len(password) < 8:
        raise ValueError("密码至少 8 位")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("密码 UTF-8 编码后不能超过 72 字节")


def hash_password(password: str) -> str:
    validate_password_policy(password)
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    return pwd_context.verify(password, password_hash)


def ensure_csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def validate_csrf(request: Request, token: str | None) -> None:
    session_token = request.session.get("csrf_token")
    header_token = request.headers.get("X-CSRF-Token")
    submitted_token = token or header_token
    if not session_token or not submitted_token or not secrets.compare_digest(session_token, submitted_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF 校验失败")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")
    user = db.get(User, int(user_id))
    if not user or not user.is_active:
        request.session.clear()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")
    return user


def require_role(*roles: UserRole) -> Callable:
    allowed = {role.value for role in roles}

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权限访问")
        return user

    return dependency


def login_novice(db: Session, username: str) -> User:
    normalized = username.strip()
    if not normalized:
        raise ValueError("用户名不能为空")
    user = db.scalar(select(User).where(User.username == normalized))
    if user:
        if user.role != UserRole.NOVICE.value:
            raise ValueError("该用户名不是普通用户")
        if not user.is_active:
            raise ValueError("用户已禁用")
        return user

    user = User(username=normalized, role=UserRole.NOVICE.value, is_active=True)
    db.add(user)
    db.flush()
    return user


def login_password_user(db: Session, username: str, password: str) -> User:
    user = db.scalar(select(User).where(User.username == username.strip()))
    if not user or user.role not in {UserRole.EXPERT.value, UserRole.ADMIN.value}:
        raise ValueError("用户名或密码错误")
    if not user.is_active:
        raise ValueError("用户已禁用")
    if not verify_password(password, user.password_hash):
        raise ValueError("用户名或密码错误")
    return user


def set_session(request: Request, user: User) -> None:
    request.session["user_id"] = user.id
    request.session["username"] = user.username
    request.session["role"] = user.role
    ensure_csrf_token(request)
