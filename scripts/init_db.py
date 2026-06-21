from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings
from app.database import SessionLocal, create_database
from app.services.dimensions import initialize_dimensions


def main() -> None:
    create_database()
    with SessionLocal() as db:
        initialize_dimensions(db)
    settings.paths.audio_library_dir.mkdir(parents=True, exist_ok=True)
    print("Database, rating dimensions, and audio directory initialized.")


if __name__ == "__main__":
    main()
