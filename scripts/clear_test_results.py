from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, update

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings
from app.constants import TrackStatus
from app.database import SessionLocal, engine
from app.models import IssueMark, Rating, RatingScore, SkipLog, StateAuditLog, Track


def _database_path() -> Path | None:
    if engine.url.get_backend_name() != "sqlite":
        return None
    database = engine.url.database
    if not database:
        return None
    return Path(database)


def _backup_database() -> Path:
    database_path = _database_path()
    if database_path is None or not database_path.exists():
        raise RuntimeError("SQLite database file was not found.")

    settings.paths.backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = settings.paths.backup_dir / f"app_before_clear_results_{timestamp}.db"

    with sqlite3.connect(database_path) as source:
        source.execute("PRAGMA wal_checkpoint(FULL)")
        with sqlite3.connect(backup_path) as target:
            source.backup(target)

    return backup_path


def clear_results(make_backup: bool) -> dict[str, int | str]:
    backup_path = _backup_database() if make_backup else None

    with SessionLocal() as db:
        counts: dict[str, int | str] = {}

        for name, model in (
            ("rating_scores", RatingScore),
            ("ratings", Rating),
            ("skip_logs", SkipLog),
            ("issue_marks", IssueMark),
            ("state_audit_logs", StateAuditLog),
        ):
            result = db.execute(delete(model))
            counts[name] = result.rowcount or 0

        result = db.execute(
            update(Track)
            .where(Track.status != TrackStatus.FILE_MISSING.value)
            .values(
                status=TrackStatus.NOVICE_PENDING.value,
                system_suggested_status=None,
                finalized_at=None,
                approved_at=None,
            )
        )
        counts["tracks_reset"] = result.rowcount or 0

        db.commit()

    if backup_path is not None:
        counts["backup_path"] = str(backup_path)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clear test ratings and review results while keeping users, tracks, batches, and metadata."
    )
    parser.add_argument("--yes", action="store_true", help="Run without interactive confirmation.")
    parser.add_argument("--no-backup", action="store_true", help="Do not create a database backup before clearing.")
    args = parser.parse_args()

    if not args.yes:
        answer = input(
            "This will delete ratings, skips, issue marks, state audit logs, and reset track statuses. Continue? [y/N] "
        )
        if answer.strip().lower() not in {"y", "yes"}:
            print("Cancelled.")
            return

    counts = clear_results(make_backup=not args.no_backup)
    if "backup_path" in counts:
        print(f"Backup: {counts.pop('backup_path')}")
    for name, count in counts.items():
        print(f"{name}: {count}")
    print("Done.")


if __name__ == "__main__":
    main()
