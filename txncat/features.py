"""Предобработка и признаки. Версии фиксируются в конфиге (preprocessing.version, features.version)."""
from __future__ import annotations

import re

from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer

_TRANSLIT = {
    "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Е": "E", "Ё": "E", "Ж": "ZH", "З": "Z",
    "И": "I", "Й": "Y", "К": "K", "Л": "L", "М": "M", "Н": "N", "О": "O", "П": "P", "Р": "R",
    "С": "S", "Т": "T", "У": "U", "Ф": "F", "Х": "KH", "Ц": "TS", "Ч": "CH", "Ш": "SH",
    "Щ": "SHCH", "Ъ": "", "Ы": "Y", "Ь": "", "Э": "E", "Ю": "YU", "Я": "YA",
}
_DIGITS = re.compile(r"\d+")
_SPACES = re.compile(r"\s+")
_NOISE_WORDS = re.compile(r"\b(RUB|RUS|POS|ONLINE|SBP|OPLATA V|PURCHASE)\b")


def preprocess_one(text: str, translit: bool = False, strip_digits: bool = True,
                   drop_noise_words: bool = False) -> str:
    t = text.upper()
    if translit:
        t = "".join(_TRANSLIT.get(ch, ch) for ch in t)
    if strip_digits:
        t = _DIGITS.sub(" ", t)
    if drop_noise_words:
        t = _NOISE_WORDS.sub(" ", t)
    return _SPACES.sub(" ", t).strip()


def preprocess_batch(texts, translit: bool = False, strip_digits: bool = True,
                     drop_noise_words: bool = False):
    return [preprocess_one(t, translit, strip_digits, drop_noise_words) for t in texts]


def build_pipeline(cfg: dict) -> Pipeline:
    pp = cfg["preprocessing"]
    fe = cfg["features"]
    md = cfg["model"]

    pre = FunctionTransformer(
        preprocess_batch,
        kw_args={"translit": pp.get("translit", False), "strip_digits": pp.get("strip_digits", True),
                 "drop_noise_words": pp.get("drop_noise_words", False)},
    )
    vec_kwargs = dict(
        analyzer=fe["analyzer"],
        ngram_range=tuple(fe["ngram_range"]),
        min_df=fe.get("min_df", 1),
        max_features=fe.get("max_features"),
        lowercase=False,
    )
    if fe["analyzer"] == "word":
        vec_kwargs["token_pattern"] = r"(?u)\b[^\W\d_]{2,}\b"
    vec = TfidfVectorizer(sublinear_tf=fe.get("sublinear_tf", False), **vec_kwargs) if fe.get("tfidf") \
        else CountVectorizer(**vec_kwargs)

    if md["type"] == "naive_bayes":
        clf = MultinomialNB(**md.get("params", {}))
    elif md["type"] == "logreg":
        clf = LogisticRegression(random_state=cfg.get("seed", 42), **md.get("params", {}))
    else:
        raise ValueError(f"unknown model type {md['type']}")
    return Pipeline([("preprocess", pre), ("vectorizer", vec), ("clf", clf)])
