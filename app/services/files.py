from __future__ import annotations

from pathlib import Path


def to_storage_relative_path(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def resolve_audio_path(root: Path, relative_path: str) -> Path:
    candidate = (root / Path(relative_path)).resolve()
    root_resolved = root.resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise ValueError("非法文件路径")
    return candidate
