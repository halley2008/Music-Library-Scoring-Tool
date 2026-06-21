from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.database import SessionLocal, check_database, create_database
from app.routers import (
    admin_import,
    admin_system,
    admin_tracks,
    admin_users,
    audio,
    auth,
    expert,
    export,
    health,
    novice,
)
from app.services.dimensions import initialize_dimensions
from app.web import templates


def create_app() -> FastAPI:
    _configure_logging()
    app = FastAPI(title="曲库打分工具", version=settings.app.version)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.security.session_secret,
        max_age=settings.security.session_days * 86400,
    )
    app.middleware("http")(_request_context)
    app.mount("/static", StaticFiles(directory="app/static"), name="static")

    app.include_router(auth.router)
    app.include_router(novice.router)
    app.include_router(expert.router)
    app.include_router(audio.router)
    app.include_router(admin_system.router)
    app.include_router(admin_tracks.router)
    app.include_router(admin_import.router)
    app.include_router(admin_users.router)
    app.include_router(export.router)
    app.include_router(health.router)

    @app.on_event("startup")
    def startup_checks() -> None:
        create_database()
        check_database()
        with SessionLocal() as db:
            initialize_dimensions(db)

    @app.get("/", include_in_schema=False)
    def root(request: Request):
        role = request.session.get("role")
        if role == "admin":
            return RedirectResponse("/admin")
        if role == "expert":
            return RedirectResponse("/expert/tracks")
        if role == "novice":
            return RedirectResponse("/novice/rate")
        return RedirectResponse("/login")

    @app.exception_handler(401)
    async def unauthorized(request: Request, exc):  # noqa: ANN001
        return RedirectResponse("/login")

    @app.exception_handler(403)
    async def forbidden(request: Request, exc):  # noqa: ANN001
        return templates.TemplateResponse(
            "error.html",
            {"request": request, "title": "无权限", "message": "当前账号无权限访问"},
            status_code=403,
        )

    @app.exception_handler(404)
    async def not_found(request: Request, exc):  # noqa: ANN001
        return templates.TemplateResponse(
            "error.html",
            {"request": request, "title": "未找到", "message": "资源不存在"},
            status_code=404,
        )

    @app.exception_handler(Exception)
    async def server_error(request: Request, exc: Exception):
        logging.exception("Unhandled error request_id=%s", getattr(request.state, "request_id", "-"))
        return templates.TemplateResponse(
            "error.html",
            {"request": request, "title": "系统错误", "message": "系统异常，请查看日志"},
            status_code=500,
        )

    return app


async def _request_context(request: Request, call_next):
    request.state.request_id = uuid4().hex[:12]
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


def _configure_logging() -> None:
    settings.logging.file.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        settings.logging.file,
        maxBytes=settings.logging.max_bytes,
        backupCount=settings.logging.backup_count,
        encoding="utf-8",
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[handler, logging.StreamHandler()],
    )


app = create_app()
