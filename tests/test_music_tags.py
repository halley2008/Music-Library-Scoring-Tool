import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.services.music_tags as music_tags
from app.constants import DimensionRole, RatingStatus, TagFit, TrackStatus, UserRole
from app.database import Base
from app.models import Rating, RatingDimension, Track, User
from app.services.import_export import _export_rows
from app.services.music_tags import TrackTags, tags_for_track
from app.services.ratings import submit_novice_rating
from app.services.validation import ValidationError


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    return Session(engine)


def _reset_tag_cache() -> None:
    music_tags._CACHE_MTIME = None
    music_tags._CACHE_DATA = {}


def test_tags_for_track_uses_filename_and_top_three_threshold(monkeypatch: pytest.MonkeyPatch, tmp_path):
    tag_path = tmp_path / "music_tag.json"
    tag_path.write_text(
        json.dumps(
            {
                "song.wav": {
                    "scene_mapping": [
                        {"scene": "A", "score": 0.6},
                        {"scene": "B", "score": 0.9},
                        {"scene": "C", "score": 0.8},
                        {"scene": "D", "score": 0.7},
                        {"scene": "E", "score": 0.7},
                    ],
                    "emotional_style": "温馨",
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(music_tags, "music_tag_path", lambda: tag_path)
    _reset_tag_cache()
    track = Track(display_code="T000001", relative_path="song.wav", content_hash="a" * 64, format="wav", status="novice_pending")

    tags = tags_for_track(track)

    assert tags.scenes == ("B", "C", "D")
    assert tags.emotional_style == "温馨"


def test_novice_rating_requires_tag_fit_when_tags_are_visible():
    with _session() as db:
        user = User(username="novice", role=UserRole.NOVICE.value, is_active=True)
        track = Track(
            display_code="T000001",
            relative_path="song.wav",
            content_hash="a" * 64,
            format="wav",
            status=TrackStatus.NOVICE_PENDING.value,
        )
        db.add_all(
            [
                user,
                track,
                RatingDimension(
                    name="MOS",
                    role=DimensionRole.NOVICE.value,
                    min_score=1.0,
                    max_score=5.0,
                    step=0.1,
                    is_active=True,
                    sort_order=1,
                ),
            ]
        )
        db.flush()

        with pytest.raises(ValidationError, match="请选择标签符合度"):
            submit_novice_rating(
                db,
                user=user,
                track_id=track.id,
                score_value="4.0",
                comment=None,
                played_seconds=0,
                max_position_seconds=0,
                submit_elapsed_seconds=0,
                tags_required=True,
            )

        rating = submit_novice_rating(
            db,
            user=user,
            track_id=track.id,
            score_value="4.0",
            comment=None,
            played_seconds=0,
            max_position_seconds=0,
            submit_elapsed_seconds=0,
            tag_fit=TagFit.PARTIALLY_FIT.value,
            tag_fit_comment="场景不准",
            tags_required=True,
        )

        assert rating.tag_fit == TagFit.PARTIALLY_FIT.value
        assert rating.tag_fit_comment == "场景不准"


def test_export_rows_include_tags_and_novice_tag_fit_stats(monkeypatch: pytest.MonkeyPatch):
    with _session() as db:
        track = Track(
            display_code="T000001",
            relative_path="song.wav",
            content_hash="a" * 64,
            format="wav",
            status=TrackStatus.APPROVED.value,
        )
        users = [
            User(username="n1", role=UserRole.NOVICE.value, is_active=True),
            User(username="n2", role=UserRole.NOVICE.value, is_active=True),
            User(username="n3", role=UserRole.NOVICE.value, is_active=True),
        ]
        db.add_all([track, *users])
        db.flush()
        db.add_all(
            [
                Rating(track_id=track.id, user_id=users[0].id, role="novice", status=RatingStatus.ACTIVE.value, total_score=4.0, tag_fit=TagFit.NOT_FIT.value),
                Rating(track_id=track.id, user_id=users[1].id, role="novice", status=RatingStatus.ACTIVE.value, total_score=4.0, tag_fit=TagFit.PARTIALLY_FIT.value),
                Rating(track_id=track.id, user_id=users[2].id, role="novice", status=RatingStatus.ACTIVE.value, total_score=5.0, tag_fit=TagFit.VERY_FIT.value),
            ]
        )
        db.flush()
        monkeypatch.setattr("app.services.import_export.tags_for_track", lambda _track: TrackTags(("生活", "旅行"), "温馨"))

        row = _export_rows(db, [track])[0]

        assert row[2] == "生活、旅行"
        assert row[3] == "温馨"
        assert row[7:10] == [1, 1, 1]
