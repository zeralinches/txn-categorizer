"""Адаптер модели: единая точка inference для eval, сервиса и тестов."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import joblib

from . import OTHER
from .validation import validate_text


@dataclass
class Prediction:
    category: str
    confidence: float
    low_confidence: bool


class Predictor(Protocol):
    version: str
    run_id: str | None

    def predict(self, text: str) -> Prediction: ...


class SklearnPredictor:
    """Обёртка над sklearn Pipeline + порог уверенности (ниже порога → 'other')."""

    def __init__(self, pipeline, confidence_threshold: float, version: str = "dev",
                 run_id: str | None = None, manifest: dict | None = None):
        self.pipeline = pipeline
        self.threshold = confidence_threshold
        self.version = version
        self.run_id = run_id
        self.manifest = manifest or {}

    def predict(self, text: str) -> Prediction:
        return self.predict_many([text])[0]

    def predict_many(self, texts: list[str]) -> list[Prediction]:
        probas = self.pipeline.predict_proba(texts)
        classes = self.pipeline.classes_
        out = []
        for row in probas:
            i = int(row.argmax())
            conf = float(row[i])
            low = conf < self.threshold
            out.append(Prediction(OTHER if low else str(classes[i]), round(conf, 4), low))
        return out

    @classmethod
    def load(cls, release_dir: str | Path) -> "SklearnPredictor":
        release_dir = Path(release_dir)
        manifest = json.loads((release_dir / "manifest.json").read_text(encoding="utf-8"))
        pipe = joblib.load(release_dir / "model.joblib")
        return cls(pipe, manifest["confidence_threshold"], manifest["release_version"],
                   manifest.get("mlflow_run_id"), manifest)


class StubPredictor:
    """Подменная модель для тестов и CI: без файлов модели и без обучения."""

    version = "stub-0"
    run_id = None

    def predict(self, text: str) -> Prediction:
        t = text.upper()
        if "TAXI" in t:
            return Prediction("transport", 0.99, False)
        return Prediction(OTHER, 0.1, True)


def classify(predictor: Predictor, raw_text: object) -> tuple[str, Prediction | None, str | None]:
    """Валидация + inference. Возвращает (статус, предсказание, код ошибки)."""
    v = validate_text(raw_text)
    if not v.ok:
        return "invalid", None, v.code
    return "ok", predictor.predict(v.text), None
