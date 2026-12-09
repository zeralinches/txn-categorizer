"""Модель и предобработка без MLflow и без файлов релиза: обучаем кандидата на лету (< 1 c на CPU)."""
import pandas as pd
import pytest

from pipeline.common import ROOT, load_config
from txncat import OTHER
from txncat.features import build_pipeline, preprocess_one
from txncat.predictor import SklearnPredictor
from txncat.validation import validate_text


def test_preprocess_translit_and_digits():
    assert preprocess_one("Оплата в ВкусВилл 312.50", translit=True) == "OPLATA V VKUSVILL ."
    assert preprocess_one("PYATEROCHKA 14567 MOSCOW", translit=False) == "PYATEROCHKA MOSCOW"


@pytest.mark.parametrize("raw,code", [("", "empty_input"), ("  \n ", "empty_input"), ("123 ***", "no_letters"),
                                      ("A" * 201, "too_long"), (None, "not_a_string")])
def test_validation_codes(raw, code):
    assert validate_text(raw).code == code


@pytest.fixture(scope="module")
def candidate():
    cfg = load_config("configs/candidate.yaml")
    df = pd.read_csv(ROOT / cfg["data"]["raw_path"], dtype=str, keep_default_na=False)
    pipe = build_pipeline(cfg).fit(df["text"], df["category"])
    return SklearnPredictor(pipe, cfg["confidence_threshold"], "test")


@pytest.mark.parametrize("text,expected", [
    ("PYATEROCHKA 14567 MOSCOW RUS", "groceries"),
    ("YANDEX*5814*EDA MOSCOW", "restaurants"),
    ("YANDEX*4121*PLUS", "subscriptions"),
    ("Оплата в ВкусВилл 312.50 RUB", "groceries"),
])
def test_candidate_known_cases(candidate, text, expected):
    assert candidate.predict(text).category == expected


def test_candidate_gibberish_is_low_confidence(candidate):
    p = candidate.predict("XQZ7 PLKMN ZZ")
    assert p.low_confidence and p.category == OTHER
