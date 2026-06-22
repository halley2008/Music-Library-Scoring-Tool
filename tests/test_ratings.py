from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.constants import DimensionRole, RatingStatus, TrackStatus, UserRole
from app.database import Base
from app.models import Rating, RatingDimension, Track, User
from app.services.ratings import expert_progress, novice_progress, novice_stats, submit_novice_rating, trigger_novice_screening
from app.services.validation import ValidationError


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    return Session(engine)


def _seed(db: Session, novice_count: int = 1) -> tuple[list[User], User, Track]:
    novices = [User(username=f"novice_{index}", role=UserRole.NOVICE.value, is_active=True) for index in range(novice_count)]
    admin = User(username="admin", role=UserRole.ADMIN.value, is_active=True)
    track = Track(
        display_code="T000001",
        relative_path="batch/song.wav",
        content_hash="a" * 64,
        format="wav",
        status=TrackStatus.NOVICE_PENDING.value,
    )
    db.add_all(
        [
            *novices,
            admin,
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
    return novices, admin, track


def _submit(db: Session, user: User, track: Track, score: str) -> Rating:
    return submit_novice_rating(
        db,
        user=user,
        track_id=track.id,
        score_value=score,
        comment=None,
        played_seconds=1,
        max_position_seconds=1,
        submit_elapsed_seconds=2,
    )


def test_novice_modifying_rating_only_counts_latest_active_rating():
    with _session() as db:
        novices, _admin, track = _seed(db)
        user = novices[0]

        first = _submit(db, user, track, "2.0")
        second = _submit(db, user, track, "4.5")
        db.flush()

        ratings = db.scalars(select(Rating).order_by(Rating.id)).all()
        stats = novice_stats(db, track.id)

        assert ratings == [first, second]
        assert first.status == RatingStatus.SUPERSEDED.value
        assert first.superseded_by_rating_id == second.id
        assert second.status == RatingStatus.ACTIVE.value
        assert stats.count == 1
        assert stats.average == 4.5
        assert track.status == TrackStatus.NOVICE_SCORING.value


def test_novice_submit_does_not_auto_enter_expert_pool():
    with _session() as db:
        novices, _admin, track = _seed(db, novice_count=3)

        _submit(db, novices[0], track, "4.0")
        _submit(db, novices[1], track, "4.2")
        _submit(db, novices[2], track, "4.5")
        db.flush()

        assert track.status == TrackStatus.NOVICE_SCORING.value


def test_admin_trigger_moves_qualified_track_to_expert_pool():
    with _session() as db:
        novices, admin, track = _seed(db, novice_count=3)
        _submit(db, novices[0], track, "4.0")
        _submit(db, novices[1], track, "4.2")
        _submit(db, novices[2], track, "4.5")

        result = trigger_novice_screening(db, track=track, operator=admin)
        db.flush()

        assert result.active_count == 3
        assert result.outcome == TrackStatus.EXPERT_PENDING.value
        assert track.status == TrackStatus.EXPERT_PENDING.value


def test_admin_trigger_with_insufficient_scores_keeps_novice_stage_unlocked():
    with _session() as db:
        novices, admin, track = _seed(db, novice_count=2)
        _submit(db, novices[0], track, "4.0")
        _submit(db, novices[1], track, "4.2")

        result = trigger_novice_screening(db, track=track, operator=admin)
        modified = _submit(db, novices[0], track, "5.0")
        db.flush()

        assert result.active_count == 2
        assert result.outcome == "insufficient"
        assert track.status == TrackStatus.NOVICE_SCORING.value
        assert modified.status == RatingStatus.ACTIVE.value
        assert novice_stats(db, track.id).average == 4.6


def test_novice_cannot_modify_after_track_leaves_novice_stage():
    with _session() as db:
        novices, _admin, track = _seed(db)
        user = novices[0]
        _submit(db, user, track, "4.0")
        track.status = TrackStatus.EXPERT_PENDING.value

        try:
            _submit(db, user, track, "5.0")
        except ValidationError as exc:
            assert "不能修改评分" in str(exc)
            return
        raise AssertionError("Expected rating modification to be blocked")


def test_novice_progress_counts_current_novice_pool_only():
    with _session() as db:
        novices, _admin, track = _seed(db)
        user = novices[0]
        other_track = Track(
            display_code="T000002",
            relative_path="batch/song2.wav",
            content_hash="b" * 64,
            format="wav",
            status=TrackStatus.NOVICE_SCORING.value,
        )
        expert_track = Track(
            display_code="T000003",
            relative_path="batch/song3.wav",
            content_hash="c" * 64,
            format="wav",
            status=TrackStatus.EXPERT_PENDING.value,
        )
        db.add_all([other_track, expert_track])
        db.flush()
        _submit(db, user, track, "4.0")

        progress = novice_progress(db, user)

        assert progress.total == 2
        assert progress.rated == 1
        assert progress.remaining == 1


def test_expert_progress_counts_current_expert_pool_only():
    with _session() as db:
        expert = User(username="expert", role=UserRole.EXPERT.value, is_active=True)
        pending = Track(
            display_code="T000010",
            relative_path="batch/expert1.wav",
            content_hash="d" * 64,
            format="wav",
            status=TrackStatus.EXPERT_PENDING.value,
        )
        review = Track(
            display_code="T000011",
            relative_path="batch/expert2.wav",
            content_hash="e" * 64,
            format="wav",
            status=TrackStatus.REVIEW_PENDING.value,
        )
        approved = Track(
            display_code="T000012",
            relative_path="batch/expert3.wav",
            content_hash="f" * 64,
            format="wav",
            status=TrackStatus.APPROVED.value,
        )
        db.add_all([expert, pending, review, approved])
        db.flush()
        db.add(Rating(track_id=review.id, user_id=expert.id, role="expert", status=RatingStatus.ACTIVE.value, total_score=3.8))
        db.add(Rating(track_id=approved.id, user_id=expert.id, role="expert", status=RatingStatus.ACTIVE.value, total_score=4.2))
        db.flush()

        progress = expert_progress(db, expert)

        assert progress.total == 2
        assert progress.rated == 1
        assert progress.remaining == 1
