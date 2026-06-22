from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.constants import TrackStatus
from app.database import Base
from app.models import Track
from app.routers.export import _export_tracks


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    return Session(engine)


def _track(display_code: str, relative_path: str, status: TrackStatus, title: str | None = None) -> Track:
    return Track(
        display_code=display_code,
        relative_path=relative_path,
        content_hash=display_code.lower().rjust(64, "a")[-64:],
        format="wav",
        status=status.value,
        title=title,
    )


def test_direct_export_defaults_to_approved_tracks():
    with _session() as db:
        approved = _track("T000001", "approved.wav", TrackStatus.APPROVED)
        pending = _track("T000002", "pending.wav", TrackStatus.NOVICE_PENDING)
        db.add_all([approved, pending])
        db.flush()

        tracks = _export_tracks(db, status=None)

        assert tracks == [approved]


def test_filtered_export_without_status_exports_all_matching_tracks():
    with _session() as db:
        approved = _track("T000001", "approved.wav", TrackStatus.APPROVED)
        pending = _track("T000002", "pending.wav", TrackStatus.NOVICE_PENDING)
        db.add_all([approved, pending])
        db.flush()

        tracks = _export_tracks(db, status="", scope="filtered")

        assert tracks == [approved, pending]


def test_filtered_export_uses_keyword():
    with _session() as db:
        matched = _track("T000001", "batch/matched.wav", TrackStatus.NOVICE_PENDING, title="Target")
        other = _track("T000002", "batch/other.wav", TrackStatus.NOVICE_PENDING, title="Other")
        db.add_all([matched, other])
        db.flush()

        tracks = _export_tracks(db, status="", keyword="Target", scope="filtered")

        assert tracks == [matched]
