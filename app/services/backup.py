from __future__ import annotations

import shutil
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import ROOT_DIR, settings
from app.database import engine
from app.models import BackupLog, User
from app.services.music_tags import music_tag_path


def create_backup(db: Session, operator: User) -> Path:
    settings.paths.backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = settings.paths.backup_dir / f"backup_{timestamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    db_backup = backup_dir / "app.db"
    _backup_sqlite_database(db_backup)
    _copy_if_exists(ROOT_DIR / "config.yaml", backup_dir / "config.yaml")
    _copy_if_exists(music_tag_path(), backup_dir / "music_tag.json")

    zip_path = settings.paths.backup_dir / f"music_rating_backup_{timestamp}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in backup_dir.rglob("*"):
            archive.write(path, path.relative_to(backup_dir))
    shutil.rmtree(backup_dir, ignore_errors=True)

    db.add(BackupLog(operator_id=operator.id, backup_path=str(zip_path), status="success", message="备份完成"))
    return zip_path


def _backup_sqlite_database(destination: Path) -> None:
    raw_connection = engine.raw_connection()
    try:
        source = raw_connection.connection
        target = sqlite3.connect(destination)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        raw_connection.close()


def _copy_if_exists(source: Path, destination: Path) -> None:
    if source.exists():
        shutil.copy2(source, destination)
