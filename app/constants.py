from enum import StrEnum


class UserRole(StrEnum):
    NOVICE = "novice"
    EXPERT = "expert"
    ADMIN = "admin"


class TrackStatus(StrEnum):
    NEW = "new"
    NOVICE_PENDING = "novice_pending"
    NOVICE_SCORING = "novice_scoring"
    EXPERT_PENDING = "expert_pending"
    EXPERT_SCORED = "expert_scored"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVIEW_PENDING = "review_pending"
    FILE_MISSING = "file_missing"


class RatingStatus(StrEnum):
    ACTIVE = "active"
    VOIDED = "voided"
    SUPERSEDED = "superseded"


class RatingRole(StrEnum):
    NOVICE = "novice"
    EXPERT = "expert"


class TagFit(StrEnum):
    NOT_FIT = "not_fit"
    PARTIALLY_FIT = "partially_fit"
    VERY_FIT = "very_fit"


class DimensionRole(StrEnum):
    NOVICE = "novice"
    EXPERT = "expert"


class IssueType(StrEnum):
    UNPLAYABLE = "无法播放"
    QUALITY = "音质异常"
    BAD_EDGES = "开头/结尾异常"
    UNSUITABLE = "内容不适合"
    OTHER = "其他"


NOVICE_MOS_DIMENSION = "MOS"

EXPERT_DIMENSIONS = [
    "主观喜好",
    "旋律记忆点",
    "编曲/配器完成度",
    "节奏/律动适配性",
    "情绪表达清晰度",
    "音质/混音质量",
    "一键成片适配度",
]

TRACK_STATUS_LABELS = {
    TrackStatus.NEW: "新导入",
    TrackStatus.NOVICE_PENDING: "普通用户待评",
    TrackStatus.NOVICE_SCORING: "普通用户评分中",
    TrackStatus.EXPERT_PENDING: "专家待评",
    TrackStatus.EXPERT_SCORED: "专家已评分",
    TrackStatus.APPROVED: "准入",
    TrackStatus.REJECTED: "拒绝",
    TrackStatus.REVIEW_PENDING: "待复核",
    TrackStatus.FILE_MISSING: "文件缺失",
}

ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav"}

TAG_FIT_LABELS = {
    TagFit.NOT_FIT: "完全不符合",
    TagFit.PARTIALLY_FIT: "部分符合",
    TagFit.VERY_FIT: "非常符合",
}
