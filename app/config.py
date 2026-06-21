from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


ROOT_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class ServerConfig:
    host: str
    port: int


@dataclass(frozen=True)
class DatabaseConfig:
    url: str


@dataclass(frozen=True)
class PathsConfig:
    audio_library_dir: Path
    metadata_template_path: Path
    backup_dir: Path


@dataclass(frozen=True)
class LoggingConfig:
    file: Path
    max_bytes: int
    backup_count: int


@dataclass(frozen=True)
class SecurityConfig:
    session_secret: str
    session_days: int


@dataclass(frozen=True)
class AppConfig:
    version: str


@dataclass(frozen=True)
class Settings:
    server: ServerConfig
    database: DatabaseConfig
    paths: PathsConfig
    logging: LoggingConfig
    security: SecurityConfig
    app: AppConfig


def load_settings(config_path: Path | None = None) -> Settings:
    path = config_path or ROOT_DIR / "config.yaml"
    raw = _read_yaml(path)

    audio_dir = _path(raw, "paths.audio_library_dir", ROOT_DIR / "audio")
    metadata_template = _path(
        raw,
        "paths.metadata_template_path",
        audio_dir / "metadata_import_template.xlsx",
    )
    backup_dir = _path(raw, "paths.backup_dir", ROOT_DIR / "data" / "backups")
    log_file = _path(raw, "logging.file", ROOT_DIR / "logs" / "app.log")

    return Settings(
        server=ServerConfig(
            host=os.getenv("APP_HOST", _value(raw, "server.host", "0.0.0.0")),
            port=int(os.getenv("APP_PORT", _value(raw, "server.port", 8000))),
        ),
        database=DatabaseConfig(
            url=os.getenv("DATABASE_URL", _value(raw, "database.url", "sqlite:///data/app.db"))
        ),
        paths=PathsConfig(
            audio_library_dir=audio_dir,
            metadata_template_path=metadata_template,
            backup_dir=backup_dir,
        ),
        logging=LoggingConfig(
            file=log_file,
            max_bytes=int(_value(raw, "logging.max_bytes", 20_971_520)),
            backup_count=int(_value(raw, "logging.backup_count", 10)),
        ),
        security=SecurityConfig(
            session_secret=os.getenv(
                "SESSION_SECRET",
                _value(raw, "security.session_secret", "change-me-in-config-yaml"),
            ),
            session_days=int(_value(raw, "security.session_days", 7)),
        ),
        app=AppConfig(version=str(_value(raw, "app.version", "0.1.0"))),
    )


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def _value(raw: dict[str, Any], dotted_key: str, default: Any) -> Any:
    current: Any = raw
    for part in dotted_key.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def _path(raw: dict[str, Any], dotted_key: str, default: Path) -> Path:
    value = _value(raw, dotted_key, default)
    path = Path(value)
    if not path.is_absolute():
        path = ROOT_DIR / path
    return path


settings = load_settings()
