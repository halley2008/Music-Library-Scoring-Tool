from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime

from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import RatingRole, TAG_FIT_LABELS, TagFit
from app.models import MetadataImport, MetadataImportRow, Rating, RatingScore, Track, User
from app.services.music_tags import tags_for_track, visible_scene_text
from app.services.ratings import expert_active_rating, novice_stats, tag_fit_stats


CLEAR_VALUE = "__CLEAR__"


@dataclass(frozen=True)
class ImportResult:
    import_id: int
    success_count: int
    failed_count: int


def import_metadata(
    db: Session,
    *,
    filename: str,
    content: bytes,
    operator: User,
    batch_id: int | None,
) -> ImportResult:
    rows = _read_rows(filename, content)
    task = MetadataImport(
        filename=filename,
        operator_id=operator.id,
        batch_id=batch_id,
        status="running",
    )
    db.add(task)
    db.flush()

    success = failed = 0
    for row_number, row in enumerate(rows, start=2):
        relative_path = (row.get("文件相对路径") or "").strip().replace("\\", "/")
        if not relative_path:
            _add_import_row(db, task.id, row_number, relative_path, "failed", "文件相对路径不能为空")
            failed += 1
            continue
        track = db.scalar(select(Track).where(Track.relative_path == relative_path).order_by(Track.id.desc()))
        if not track:
            _add_import_row(db, task.id, row_number, relative_path, "failed", "未匹配到歌曲")
            failed += 1
            continue
        _apply_metadata(track, row)
        _add_import_row(db, task.id, row_number, relative_path, "success", "已更新")
        success += 1

    task.success_count = success
    task.failed_count = failed
    task.status = "finished"
    db.flush()
    return ImportResult(task.id, success, failed)


def export_tracks_csv(db: Session, tracks: list[Track]) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(_export_headers(db))
    for row in _export_rows(db, tracks):
        writer.writerow(row)
    return ("\ufeff" + output.getvalue()).encode("utf-8")


def export_tracks_xlsx(db: Session, tracks: list[Track]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "tracks"
    sheet.append(_export_headers(db))
    for row in _export_rows(db, tracks):
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _read_rows(filename: str, content: bytes) -> list[dict[str, str]]:
    lower = filename.lower()
    if lower.endswith(".csv"):
        text = content.decode("utf-8-sig")
        return list(csv.DictReader(io.StringIO(text)))
    if lower.endswith(".xlsx"):
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = workbook.active
        values = list(sheet.iter_rows(values_only=True))
        if not values:
            return []
        headers = [str(value).strip() if value is not None else "" for value in values[0]]
        rows: list[dict[str, str]] = []
        for raw in values[1:]:
            rows.append(
                {
                    headers[index]: "" if value is None else str(value).strip()
                    for index, value in enumerate(raw)
                    if index < len(headers) and headers[index]
                }
            )
        return rows
    raise ValueError("仅支持 CSV 或 XLSX 文件")


def _apply_metadata(track: Track, row: dict[str, str]) -> None:
    mapping = {
        "歌名": "title",
        "作者": "artist",
        "风格": "genre",
        "情绪": "mood",
    }
    for header, attr in mapping.items():
        if header not in row:
            continue
        value = row[header].strip()
        if not value:
            continue
        setattr(track, attr, None if value == CLEAR_VALUE else value)


def _add_import_row(
    db: Session,
    import_id: int,
    row_number: int,
    relative_path: str | None,
    status: str,
    message: str,
) -> None:
    db.add(
        MetadataImportRow(
            import_id=import_id,
            row_number=row_number,
            relative_path=relative_path,
            status=status,
            message=message,
        )
    )


def _export_headers(db: Session) -> list[str]:
    expert_dimensions = _expert_dimension_names(db)
    return [
        "歌曲内部 ID",
        "文件相对路径",
        "当前展示场景标签",
        "当前展示情绪标签",
        "普通用户评分人数",
        "普通用户平均 MOS",
        "低分数量",
        "普通用户标签完全不符合数量",
        "普通用户标签部分符合数量",
        "普通用户标签非常符合数量",
        "专家总均分",
        *expert_dimensions,
        "专家主观评价",
        "专家标签符合度",
        "专家标签符合度备注",
        "最终状态",
        "准入时间",
        "管理员覆盖原因",
    ]


def _export_rows(db: Session, tracks: list[Track]) -> list[list[object]]:
    dimension_names = _expert_dimension_names(db)
    rows = []
    for track in tracks:
        stats = novice_stats(db, track.id)
        expert = expert_active_rating(db, track.id)
        expert_score_map = _expert_score_map(expert)
        track_tags = tags_for_track(track)
        novice_tag_stats = tag_fit_stats(db, track.id, RatingRole.NOVICE)
        rows.append(
            [
                track.id,
                track.relative_path,
                visible_scene_text(track_tags),
                track_tags.emotional_style or "",
                stats.count,
                stats.average or "",
                stats.low_count,
                novice_tag_stats[TagFit.NOT_FIT.value],
                novice_tag_stats[TagFit.PARTIALLY_FIT.value],
                novice_tag_stats[TagFit.VERY_FIT.value],
                float(expert.total_score) if expert and expert.total_score is not None else "",
                *[expert_score_map.get(name, "") for name in dimension_names],
                expert.comment if expert and expert.comment else "",
                TAG_FIT_LABELS.get(expert.tag_fit, expert.tag_fit or "") if expert else "",
                expert.tag_fit_comment if expert and expert.tag_fit_comment else "",
                track.status,
                track.approved_at.isoformat(sep=" ", timespec="seconds") if track.approved_at else "",
                "",
            ]
        )
    return rows


def _expert_dimension_names(db: Session) -> list[str]:
    from app.constants import DimensionRole
    from app.services.dimensions import active_dimensions

    return [dimension.name for dimension in active_dimensions(db, DimensionRole.EXPERT)]


def _expert_score_map(rating: Rating | None) -> dict[str, float]:
    if not rating:
        return {}
    return {score.dimension_name_snapshot: float(score.score) for score in rating.scores}
