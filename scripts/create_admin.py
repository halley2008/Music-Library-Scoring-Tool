from __future__ import annotations

from getpass import getpass
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select

from app.constants import UserRole
from app.database import SessionLocal, create_database
from app.models import User
from app.services.auth import hash_password, validate_password_policy


def main() -> None:
    create_database()
    username = input("管理员用户名: ").strip()
    if not username:
        raise SystemExit("用户名不能为空")
    password = getpass("管理员密码: ")
    try:
        validate_password_policy(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.username == username))
        if existing:
            existing.role = UserRole.ADMIN.value
            existing.password_hash = hash_password(password)
            existing.is_active = True
        else:
            db.add(
                User(
                    username=username,
                    role=UserRole.ADMIN.value,
                    password_hash=hash_password(password),
                    is_active=True,
                )
            )
        db.commit()
    print("管理员账号已创建或更新")


if __name__ == "__main__":
    main()
