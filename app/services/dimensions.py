from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import DimensionRole, EXPERT_DIMENSIONS, NOVICE_MOS_DIMENSION
from app.models import RatingDimension


def initialize_dimensions(db: Session) -> None:
    _ensure_dimension(db, NOVICE_MOS_DIMENSION, DimensionRole.NOVICE.value, 1)
    for index, name in enumerate(EXPERT_DIMENSIONS, start=1):
        _ensure_dimension(db, name, DimensionRole.EXPERT.value, index)
    db.commit()


def active_dimensions(db: Session, role: DimensionRole | str) -> list[RatingDimension]:
    role_value = role.value if isinstance(role, DimensionRole) else role
    return list(
        db.scalars(
            select(RatingDimension)
            .where(RatingDimension.role == role_value, RatingDimension.is_active.is_(True))
            .order_by(RatingDimension.sort_order, RatingDimension.id)
        )
    )


def _ensure_dimension(db: Session, name: str, role: str, sort_order: int) -> None:
    exists = db.scalar(
        select(RatingDimension).where(RatingDimension.name == name, RatingDimension.role == role)
    )
    if exists:
        exists.sort_order = sort_order
        exists.is_active = True
        exists.min_score = 1.0
        exists.max_score = 5.0
        exists.step = 0.1
        return
    existing_slot = db.scalar(
        select(RatingDimension).where(RatingDimension.role == role, RatingDimension.sort_order == sort_order)
    )
    if existing_slot:
        existing_slot.name = name
        existing_slot.is_active = True
        existing_slot.min_score = 1.0
        existing_slot.max_score = 5.0
        existing_slot.step = 0.1
        return
    db.add(
        RatingDimension(
            name=name,
            role=role,
            min_score=1.0,
            max_score=5.0,
            step=0.1,
            is_active=True,
            sort_order=sort_order,
        )
    )
