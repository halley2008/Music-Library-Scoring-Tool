from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.constants import UserRole
from app.models import Track, User
from app.services.files import resolve_audio_path
from app.services.state_machine import is_expert_playable, is_novice_playable


CONTENT_TYPES = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
}


def stream_audio(db: Session, request: Request, track_id: int, user: User) -> StreamingResponse:
    track = db.get(Track, track_id)
    if not track:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="歌曲不存在")
    _ensure_audio_permission(track, user)
    try:
        path = resolve_audio_path(settings.paths.audio_library_dir, track.relative_path)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="非法路径") from exc
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="音频文件不存在")

    file_size = path.stat().st_size
    range_header = request.headers.get("range")
    content_type = CONTENT_TYPES.get(track.format, "application/octet-stream")
    if not range_header:
        return StreamingResponse(
            _read_file_range(path, 0, file_size - 1),
            media_type=content_type,
            headers={"Accept-Ranges": "bytes", "Content-Length": str(file_size)},
        )

    start, end = _parse_range(range_header, file_size)
    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1),
    }
    return StreamingResponse(
        _read_file_range(path, start, end),
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type=content_type,
        headers=headers,
    )


def _ensure_audio_permission(track: Track, user: User) -> None:
    if user.role == UserRole.ADMIN.value:
        return
    if user.role == UserRole.NOVICE.value and is_novice_playable(track.status):
        return
    if user.role == UserRole.EXPERT.value and is_expert_playable(track.status):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权播放该歌曲")


def _parse_range(range_header: str, file_size: int) -> tuple[int, int]:
    try:
        unit, value = range_header.split("=", 1)
        if unit.strip().lower() != "bytes":
            raise ValueError
        start_text, end_text = value.split("-", 1)
        start = int(start_text) if start_text else 0
        end = int(end_text) if end_text else file_size - 1
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE) from exc
    if start < 0 or end >= file_size or start > end:
        raise HTTPException(status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE)
    return start, end


def _read_file_range(path: Path, start: int, end: int):
    with path.open("rb") as file:
        file.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = file.read(min(1024 * 256, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk
