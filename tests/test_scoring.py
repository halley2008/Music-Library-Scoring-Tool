from app.constants import TrackStatus
from app.services.scoring import decide_expert_status, decide_novice_status
from app.services.validation import ValidationError, parse_score


def test_novice_passes_to_expert_pool():
    decision = decide_novice_status([4.0, 4.2, 3.8])

    assert decision.status == TrackStatus.EXPERT_PENDING
    assert decision.average_score == 4.0
    assert decision.high_count == 2
    assert decision.low_count == 0


def test_novice_rejects_low_average_with_two_low_scores():
    decision = decide_novice_status([2.0, 2.8, 3.5])

    assert decision.status == TrackStatus.REJECTED


def test_novice_review_for_middle_cases():
    decision = decide_novice_status([5.0, 4.0, 2.0])

    assert decision.status == TrackStatus.REVIEW_PENDING


def test_expert_decision_thresholds():
    assert decide_expert_status(4.0) == TrackStatus.APPROVED
    assert decide_expert_status(3.5) == TrackStatus.REVIEW_PENDING
    assert decide_expert_status(3.49) == TrackStatus.REJECTED


def test_score_must_use_tenth_steps():
    assert parse_score("4.1") == 4.1
    try:
        parse_score("4.15")
    except ValidationError:
        return
    raise AssertionError("Expected validation error")
