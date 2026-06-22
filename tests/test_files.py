from pathlib import Path

import pytest

from app.services.files import resolve_audio_path


def test_resolve_audio_path_keeps_file_inside_root(tmp_path: Path):
    root = tmp_path / "audio"
    root.mkdir()
    path = resolve_audio_path(root, "batch/song.mp3")

    assert root.resolve() in path.parents


def test_resolve_audio_path_blocks_traversal(tmp_path: Path):
    root = tmp_path / "audio"
    root.mkdir()
    with pytest.raises(ValueError):
        resolve_audio_path(root, "../secret.mp3")
