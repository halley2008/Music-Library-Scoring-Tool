from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings
from app.services.import_export import create_metadata_template_bytes


def main() -> None:
    settings.paths.metadata_template_path.parent.mkdir(parents=True, exist_ok=True)
    settings.paths.metadata_template_path.write_bytes(create_metadata_template_bytes())
    print(f"模板已生成：{settings.paths.metadata_template_path}")


if __name__ == "__main__":
    main()
