from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings
from app.database import SessionLocal, create_database
from app.services.dimensions import initialize_dimensions
from app.services.import_export import create_metadata_template_bytes


def main() -> None:
    create_database()
    with SessionLocal() as db:
        initialize_dimensions(db)
    settings.paths.audio_library_dir.mkdir(parents=True, exist_ok=True)
    settings.paths.metadata_template_path.parent.mkdir(parents=True, exist_ok=True)
    if not settings.paths.metadata_template_path.exists():
        settings.paths.metadata_template_path.write_bytes(create_metadata_template_bytes())
    print("数据库和评分维度初始化完成")


if __name__ == "__main__":
    main()
