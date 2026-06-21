from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from mutagen import File as MutagenFile
from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.constants import ALLOWED_AUDIO_EXTENSIONS, TrackStatus
from app.models import Batch, FileDuplicate, ScanLog, Track, User
from app.services.files import to_storage_relative_path
from app.services.state_machine import set_track_status


scan_lock = threading.Lock()


@dataclass(frozen=True)
class AudioFileInfo:
    path: Path
    relative_path: str
    content_hash: str
    file_size: int
    duration_seconds: float | None
    bitrate: int | None
    format: str


@dataclass(frozen=True)
class ScanResult:
    scan_log_id: int
    scanned_count: int
    added_count: int
    duplicate_count: int
    missing_count: int
    failed_count: int
    message: str


def scan_audio_library(
    db: Session,
    *,
    operator: User,
    batch_id: int | None,
    create_batch_name: str | None = None,
    batch_note: str | None = None,
) -> ScanResult:
    if not scan_lock.acquire(blocking=False):
        raise RuntimeError("已有扫描任务正在执行")
    try:
        return _scan_audio_library(db, operator, batch_id, create_batch_name, batch_note)
    finally:
        scan_lock.release()


def _scan_audio_library(
    db: Session,
    operator: User,
    batch_id: int | None,
    create_batch_name: str | None,
    batch_note: str | None,
) -> ScanResult:
    audio_root = settings.paths.audio_library_dir
    if not audio_root.exists():
        raise RuntimeError(f"音源目录不存在：{audio_root}")

    batch = _resolve_batch(db, operator, batch_id, create_batch_name, batch_note)
    scan_log = ScanLog(
        batch_id=batch.id if batch else None,
        operator_id=operator.id,
        status="running",
        started_at=datetime.utcnow(),
    )
    db.add(scan_log)
    db.commit()
    db.refresh(scan_log)

    scanned = added = duplicate = failed = 0
    seen_hashes: dict[str, Track] = {}

    for path in _iter_audio_files(audio_root):
        scanned += 1
        try:
            info = inspect_audio_file(audio_root, path)
            existing_duplicate = _find_duplicate_in_context(db, info.content_hash, batch.id if batch else None)
            if existing_duplicate or info.content_hash in seen_hashes:
                original = existing_duplicate or seen_hashes[info.content_hash]
                db.add(
                    FileDuplicate(
                        track_id=original.id,
                        batch_id=batch.id if batch else None,
                        duplicate_relative_path=info.relative_path,
                        content_hash=info.content_hash,
                    )
                )
                duplicate += 1
                continue

            track = _upsert_track_for_file(db, info, batch.id if batch else None, operator.id)
            if track:
                seen_hashes[info.content_hash] = track
                added += 1
        except Exception as exc:  # noqa: BLE001 - keep scanning other files
            failed += 1
            scan_log.message = f"{scan_log.message or ''}\n{path}: {exc}".strip()

    missing = _mark_missing_files(db, audio_root, batch.id if batch else None, operator.id)
    _finish_scan_log(db, scan_log, scanned, added, duplicate, missing, failed)
    if batch:
        batch.scan_time = datetime.utcnow()
        batch.added_count += added
        batch.duplicate_count += duplicate
        batch.missing_count += missing
    db.commit()
    return ScanResult(scan_log.id, scanned, added, duplicate, missing, failed, "扫描完成")


def inspect_audio_file(root: Path, path: Path) -> AudioFileInfo:
    relative_path = to_storage_relative_path(root, path)
    audio = MutagenFile(path)
    duration = round(float(audio.info.length), 2) if audio and audio.info and hasattr(audio.info, "length") else None
    bitrate = int(audio.info.bitrate) if audio and audio.info and hasattr(audio.info, "bitrate") else None
    return AudioFileInfo(
        path=path,
        relative_path=relative_path,
        content_hash=calculate_sha256(path),
        file_size=path.stat().st_size,
        duration_seconds=duration,
        bitrate=bitrate,
        format=path.suffix.lower().lstrip("."),
    )


def calculate_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_batch(
    db: Session,
    operator: User,
    batch_id: int | None,
    create_batch_name: str | None,
    batch_note: str | None,
) -> Batch | None:
    if batch_id:
        return db.get(Batch, batch_id)
    name = (create_batch_name or "").strip()
    if not name:
        return None
    batch = Batch(name=name, note=batch_note, operator_id=operator.id, scan_time=datetime.utcnow())
    db.add(batch)
    db.flush()
    return batch


def _iter_audio_files(root: Path):
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in ALLOWED_AUDIO_EXTENSIONS:
            yield path


def _find_duplicate_in_context(db: Session, content_hash: str, batch_id: int | None) -> Track | None:
    if batch_id is None:
        return None
    return db.scalar(
        select(Track).where(Track.batch_id == batch_id, Track.content_hash == content_hash).limit(1)
    )


def _upsert_track_for_file(db: Session, info: AudioFileInfo, batch_id: int | None, operator_id: int) -> Track | None:
    existing_for_path = db.scalar(
        select(Track)
        .where(
            Track.relative_path == info.relative_path,
            Track.batch_id == batch_id,
            Track.is_current_path_version.is_(True),
        )
        .order_by(desc(Track.version_no))
    )
    if existing_for_path and existing_for_path.content_hash == info.content_hash:
        return None

    version_no = 1
    previous_track_id = None
    if existing_for_path:
        previous_track_id = existing_for_path.id
        version_no = existing_for_path.version_no + 1
        existing_for_path.is_current_path_version = False

    next_number = _next_display_number(db)
    track = Track(
        display_code=f"T{next_number:06d}",
        relative_path=info.relative_path,
        content_hash=info.content_hash,
        file_size=info.file_size,
        duration_seconds=info.duration_seconds,
        format=info.format,
        bitrate=info.bitrate,
        status=TrackStatus.NOVICE_PENDING.value,
        batch_id=batch_id,
        previous_track_id=previous_track_id,
        version_no=version_no,
        is_current_path_version=True,
        title=Path(info.relative_path).stem,
    )
    db.add(track)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None
    set_track_status(db, track, TrackStatus.NOVICE_PENDING, source="system", operator_id=operator_id, reason="扫描入库")
    return track


def _next_display_number(db: Session) -> int:
    max_id = db.scalar(select(func.max(Track.id))) or 0
    return int(max_id) + 1


def _mark_missing_files(db: Session, audio_root: Path, batch_id: int | None, operator_id: int) -> int:
    query = select(Track).where(Track.status != TrackStatus.FILE_MISSING.value)
    if batch_id is not None:
        query = query.where(Track.batch_id == batch_id)
    count = 0
    for track in db.scalars(query):
        path = audio_root / Path(track.relative_path)
        if not path.exists():
            set_track_status(db, track, TrackStatus.FILE_MISSING, source="system", operator_id=operator_id, reason="文件缺失")
            count += 1
    return count


def _finish_scan_log(
    db: Session,
    scan_log: ScanLog,
    scanned: int,
    added: int,
    duplicate: int,
    missing: int,
    failed: int,
) -> None:
    scan_log.status = "finished"
    scan_log.finished_at = datetime.utcnow()
    scan_log.scanned_count = scanned
    scan_log.added_count = added
    scan_log.duplicate_count = duplicate
    scan_log.missing_count = missing
    scan_log.failed_count = failed
    db.add(scan_log)
