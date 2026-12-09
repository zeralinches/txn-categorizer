"""Настройки сервиса из переменных окружения (см. .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    models_dir: Path
    model_version: str          # "current" → взять из models/releases/CURRENT
    model_backend: str          # "sklearn" | "stub" (stub — для тестов/CI)
    log_path: Path
    max_body_chars: int

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            models_dir=Path(os.getenv("MODELS_DIR", ROOT / "models" / "releases")),
            model_version=os.getenv("MODEL_VERSION", "current"),
            model_backend=os.getenv("MODEL_BACKEND", "sklearn"),
            log_path=Path(os.getenv("REQUEST_LOG_PATH", ROOT / "logs" / "requests.jsonl")),
            max_body_chars=int(os.getenv("MAX_BODY_CHARS", "1000")),
        )

    def resolve_version(self) -> str:
        if self.model_version != "current":
            return self.model_version
        return (self.models_dir / "CURRENT").read_text().strip()
