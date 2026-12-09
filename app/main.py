"""FastAPI-сервис категоризации транзакций.

POST /predict  {"text": "..."} → категория, уверенность, версия модели, request_id
GET  /health   — готовность (модель загружена)
GET  /version  — версия выпуска и её происхождение (run_id, commit, данные, eval)
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from txncat.predictor import SklearnPredictor, StubPredictor, classify
from .settings import Settings

logger = logging.getLogger("txncat.requests")


class PredictRequest(BaseModel):
    text: str = Field(..., description="Описание транзакции из банковской выписки",
                      examples=["PYATEROCHKA 14567 MOSCOW RUS"])


class PredictResponse(BaseModel):
    request_id: str
    category: str
    confidence: float
    low_confidence: bool
    model_version: str


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    request_id: str
    error: ErrorBody


def _setup_request_log(settings: Settings) -> None:
    settings.log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.handlers.clear()
    h = logging.FileHandler(settings.log_path, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(h)
    logger.addHandler(logging.StreamHandler())
    logger.setLevel(logging.INFO)
    logger.propagate = False


def load_predictor(settings: Settings):
    if settings.model_backend == "stub":
        return StubPredictor()
    return SklearnPredictor.load(settings.models_dir / settings.resolve_version())


def create_app(settings: Settings | None = None, predictor=None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        _setup_request_log(settings)
        app.state.predictor = predictor or load_predictor(settings)
        yield

    app = FastAPI(title="txn-categorizer", version="1.0", lifespan=lifespan)

    def log_request(rid: str, status: str, http_code: int, started: float, text_len: int | None,
                    category: str | None = None, confidence: float | None = None,
                    low_conf: bool | None = None, error_code: str | None = None) -> None:
        p = getattr(app.state, "predictor", None)
        # Текст транзакции НЕ логируется (может содержать ФИО/номер карты) — только длина.
        logger.info(json.dumps({
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "request_id": rid, "route": "/predict", "status": status, "http_code": http_code,
            "latency_ms": round((time.perf_counter() - started) * 1000, 3),
            "model_version": getattr(p, "version", None), "mlflow_run_id": getattr(p, "run_id", None),
            "input_len": text_len, "category": category, "confidence": confidence,
            "low_confidence": low_conf, "error_code": error_code,
        }, ensure_ascii=False))

    def error(rid: str, http_code: int, code: str, message: str) -> JSONResponse:
        return JSONResponse(status_code=http_code, headers={"X-Request-ID": rid},
                            content={"request_id": rid, "error": {"code": code, "message": message}})

    @app.middleware("http")
    async def request_id_mw(request: Request, call_next):
        request.state.request_id = request.headers.get("X-Request-ID", "")[:64] or uuid.uuid4().hex
        request.state.started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:  # пользователь никогда не видит traceback
            rid = request.state.request_id
            log_request(rid, "error", 500, request.state.started, None, error_code="internal_error")
            return error(rid, 500, "internal_error", "Внутренняя ошибка сервиса")
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(request: Request, exc: RequestValidationError):
        rid = request.state.request_id
        log_request(rid, "invalid", 422, request.state.started, None, error_code="bad_schema")
        return error(rid, 422, "bad_schema", "Ожидается JSON вида {\"text\": \"<строка>\"}")

    @app.post("/predict", response_model=PredictResponse,
              responses={422: {"model": ErrorResponse}, 413: {"model": ErrorResponse}})
    async def predict(body: PredictRequest, request: Request):
        rid, started = request.state.request_id, request.state.started
        if len(body.text) > settings.max_body_chars:
            log_request(rid, "invalid", 413, started, len(body.text), error_code="payload_too_large")
            return error(rid, 413, "payload_too_large", f"Текст длиннее {settings.max_body_chars} символов")
        status, pred, code = classify(app.state.predictor, body.text)
        if status == "invalid":  # модель не вызывается
            log_request(rid, "invalid", 422, started, len(body.text), error_code=code)
            from txncat.validation import validate_text
            return error(rid, 422, code, validate_text(body.text).message)
        log_request(rid, "ok", 200, started, len(body.text), pred.category, pred.confidence, pred.low_confidence)
        return PredictResponse(request_id=rid, category=pred.category, confidence=pred.confidence,
                               low_confidence=pred.low_confidence, model_version=app.state.predictor.version)

    @app.get("/health")
    async def health():
        p = getattr(app.state, "predictor", None)
        return {"status": "ok" if p is not None else "loading", "model_version": getattr(p, "version", None)}

    @app.get("/version")
    async def version():
        p = app.state.predictor
        m = getattr(p, "manifest", {}) or {}
        keys = ["release_version", "registry_version", "mlflow_run_id", "config_name", "git_commit",
                "data_version", "eval_version", "preprocessing_version", "features_version",
                "model_sha256", "confidence_threshold", "previous_release", "created_at", "metrics"]
        return {"model_version": p.version, "backend": settings.model_backend,
                **{k: m.get(k) for k in keys if k in m}}

    return app


app = create_app()
