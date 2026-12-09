import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings
from txncat.predictor import Prediction, StubPredictor


class SpyPredictor(StubPredictor):
    """Подменная модель, которая считает вызовы — чтобы проверить, что невалидный ввод её не вызывает."""

    def __init__(self):
        self.calls = 0

    def predict(self, text: str) -> Prediction:
        self.calls += 1
        return super().predict(text)


class BrokenPredictor(StubPredictor):
    def predict(self, text: str) -> Prediction:
        raise RuntimeError("model exploded: secret internals")


def make_settings(tmp_path) -> Settings:
    return Settings(models_dir=tmp_path, model_version="stub", model_backend="stub",
                    log_path=tmp_path / "requests.jsonl", max_body_chars=1000)


@pytest.fixture
def spy():
    return SpyPredictor()


@pytest.fixture
def client(tmp_path, spy):
    app = create_app(make_settings(tmp_path), predictor=spy)
    with TestClient(app) as c:
        c.log_path = tmp_path / "requests.jsonl"
        yield c


@pytest.fixture
def broken_client(tmp_path):
    app = create_app(make_settings(tmp_path), predictor=BrokenPredictor())
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
