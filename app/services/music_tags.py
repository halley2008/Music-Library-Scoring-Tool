from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

from app.config import settings
from app.models import Track


LOGGER = logging.getLogger(__name__)
SCORE_THRESHOLD = 0.7
MAX_SCENES = 3


@dataclass(frozen=True)
class TrackTags:
    scenes: tuple[str, ...] = ()
    emotional_style: str | None = None

    @property
    def has_tags(self) -> bool:
        return bool(self.scenes or self.emotional_style)


_CACHE_LOCK = Lock()
_CACHE_MTIME: float | None = None
_CACHE_DATA: dict[str, Any] = {}


def music_tag_path() -> Path:
    return settings.paths.audio_library_dir / "music_tag.json"


def tags_for_track(track: Track | None) -> TrackTags:
    if not track:
        return TrackTags()
    data = _load_tag_data()
    filename = Path(track.relative_path).name
    raw = data.get(filename)
    if not isinstance(raw, dict):
        return TrackTags()
    return TrackTags(scenes=_scene_labels(raw.get("scene_mapping")), emotional_style=_emotional_style(raw.get("emotional_style")))


def visible_scene_text(tags: TrackTags) -> str:
    return "、".join(tags.scenes)


def _load_tag_data() -> dict[str, Any]:
    path = music_tag_path()
    try:
        stat = path.stat()
    except FileNotFoundError:
        return {}

    with _CACHE_LOCK:
        global _CACHE_MTIME, _CACHE_DATA
        if _CACHE_MTIME == stat.st_mtime:
            return _CACHE_DATA
        try:
            loaded = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            LOGGER.exception("Failed to read music tag JSON: %s", path)
            _CACHE_MTIME = stat.st_mtime
            _CACHE_DATA = {}
            return _CACHE_DATA
        if not isinstance(loaded, dict):
            LOGGER.warning("music_tag.json root must be an object: %s", path)
            loaded = {}
        _CACHE_MTIME = stat.st_mtime
        _CACHE_DATA = loaded
        return _CACHE_DATA


def _scene_labels(raw: Any) -> tuple[str, ...]:
    if not isinstance(raw, list):
        return ()
    candidates: list[tuple[float, int, str]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        scene = item.get("scene")
        score = item.get("score")
        if not isinstance(scene, str) or not scene.strip():
            continue
        try:
            score_value = float(score)
        except (TypeError, ValueError):
            continue
        if score_value >= SCORE_THRESHOLD:
            candidates.append((score_value, index, scene.strip()))
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return tuple(scene for _score, _index, scene in candidates[:MAX_SCENES])


def _emotional_style(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    return value or None
