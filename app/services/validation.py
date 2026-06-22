from __future__ import annotations

from decimal import Decimal, InvalidOperation


class ValidationError(ValueError):
    pass


def parse_score(value: str | float | int) -> float:
    try:
        score = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValidationError("分数格式不正确") from exc
    if score < Decimal("1.0") or score > Decimal("5.0"):
        raise ValidationError("分数必须在 1.0 到 5.0 之间")
    if (score * 10) % 1 != 0:
        raise ValidationError("分数必须按 0.1 递增")
    return float(score)


def validate_length(value: str | None, max_length: int, field_name: str, min_length: int = 0) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    if len(stripped) < min_length:
        raise ValidationError(f"{field_name}不能少于 {min_length} 字")
    if len(stripped) > max_length:
        raise ValidationError(f"{field_name}不能超过 {max_length} 字")
    return stripped
