from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.constants import RatingStatus
from app.database import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    ratings: Mapped[list[Rating]] = relationship(back_populates="user")


class Batch(TimestampMixin, Base):
    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    scan_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    added_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missing_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    tracks: Mapped[list[Track]] = relationship(back_populates="batch")


class Track(TimestampMixin, Base):
    __tablename__ = "tracks"
    __table_args__ = (
        UniqueConstraint("display_code", name="uq_tracks_display_code"),
        UniqueConstraint("relative_path", "batch_id", "version_no", name="uq_tracks_path_batch_version"),
        Index("ix_tracks_status_batch", "status", "batch_id"),
        Index("ix_tracks_content_hash", "content_hash"),
        Index("ix_tracks_relative_path", "relative_path"),
        Index(
            "uq_tracks_batch_hash",
            "batch_id",
            "content_hash",
            unique=True,
            sqlite_where=text("batch_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_code: Mapped[str] = mapped_column(String(20), nullable=False)
    relative_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Numeric(10, 2))
    format: Mapped[str] = mapped_column(String(20), nullable=False)
    bitrate: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id"), index=True)
    title: Mapped[str | None] = mapped_column(String(200))
    artist: Mapped[str | None] = mapped_column(String(200))
    genre: Mapped[str | None] = mapped_column(String(100))
    mood: Mapped[str | None] = mapped_column(String(100))
    previous_track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"))
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_current_path_version: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    system_suggested_status: Mapped[str | None] = mapped_column(String(40))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    batch: Mapped[Batch | None] = relationship(back_populates="tracks")
    ratings: Mapped[list[Rating]] = relationship(back_populates="track")


class ScanLog(TimestampMixin, Base):
    __tablename__ = "scan_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id"))
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scanned_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    added_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missing_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    message: Mapped[str | None] = mapped_column(Text)


class FileDuplicate(TimestampMixin, Base):
    __tablename__ = "file_duplicates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id"))
    duplicate_relative_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class RatingDimension(TimestampMixin, Base):
    __tablename__ = "rating_dimensions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    min_score: Mapped[float] = mapped_column(Numeric(3, 1), default=1.0, nullable=False)
    max_score: Mapped[float] = mapped_column(Numeric(3, 1), default=5.0, nullable=False)
    step: Mapped[float] = mapped_column(Numeric(2, 1), default=0.1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    scores: Mapped[list[RatingScore]] = relationship(back_populates="dimension")


class Rating(TimestampMixin, Base):
    __tablename__ = "ratings"
    __table_args__ = (
        Index(
            "uq_active_rating",
            "track_id",
            "user_id",
            "role",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
        Index("ix_ratings_track_role_status", "track_id", "role", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    total_score: Mapped[float | None] = mapped_column(Numeric(4, 2))
    comment: Mapped[str | None] = mapped_column(Text)
    played_seconds: Mapped[float | None] = mapped_column(Numeric(10, 2))
    max_position_seconds: Mapped[float | None] = mapped_column(Numeric(10, 2))
    submit_elapsed_seconds: Mapped[float | None] = mapped_column(Numeric(10, 2))
    tag_fit: Mapped[str | None] = mapped_column(String(30))
    tag_fit_comment: Mapped[str | None] = mapped_column(Text)
    void_reason: Mapped[str | None] = mapped_column(Text)
    superseded_by_rating_id: Mapped[int | None] = mapped_column(ForeignKey("ratings.id"))

    track: Mapped[Track] = relationship(back_populates="ratings")
    user: Mapped[User] = relationship(back_populates="ratings")
    scores: Mapped[list[RatingScore]] = relationship(back_populates="rating", cascade="all, delete-orphan")


class RatingScore(TimestampMixin, Base):
    __tablename__ = "rating_scores"
    __table_args__ = (UniqueConstraint("rating_id", "dimension_id", name="uq_rating_dimension"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rating_id: Mapped[int] = mapped_column(ForeignKey("ratings.id"), nullable=False)
    dimension_id: Mapped[int] = mapped_column(ForeignKey("rating_dimensions.id"), nullable=False)
    dimension_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    score: Mapped[float] = mapped_column(Numeric(3, 1), nullable=False)

    rating: Mapped[Rating] = relationship(back_populates="scores")
    dimension: Mapped[RatingDimension] = relationship(back_populates="scores")


class SkipLog(TimestampMixin, Base):
    __tablename__ = "skip_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    issue_type: Mapped[str] = mapped_column(String(50), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)


class IssueMark(TimestampMixin, Base):
    __tablename__ = "issue_marks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    issue_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)


class StateAuditLog(TimestampMixin, Base):
    __tablename__ = "state_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), nullable=False)
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    old_status: Mapped[str | None] = mapped_column(String(40))
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)


class MetadataImport(TimestampMixin, Base):
    __tablename__ = "metadata_imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id"))
    success_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)

    rows: Mapped[list[MetadataImportRow]] = relationship(cascade="all, delete-orphan")


class MetadataImportRow(TimestampMixin, Base):
    __tablename__ = "metadata_import_rows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("metadata_imports.id"), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    relative_path: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    message: Mapped[str | None] = mapped_column(Text)


class BackupLog(TimestampMixin, Base):
    __tablename__ = "backup_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    backup_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
