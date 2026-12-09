"""Валидация входа. Выполняется ДО вызова модели: пустой/мусорный ввод модель не видит."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MAX_LEN = 200          # банковские дескрипторы короткие; длиннее — почти наверняка мусор/атака
MIN_LETTERS = 2

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_LETTER = re.compile(r"[A-Za-zА-Яа-яЁё]")


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    text: str = ""
    code: str | None = None
    message: str | None = None


def validate_text(raw: object) -> ValidationResult:
    if not isinstance(raw, str):
        return ValidationResult(False, code="not_a_string", message="Поле text должно быть строкой")
    text = unicodedata.normalize("NFKC", raw)
    text = _CONTROL.sub(" ", text).strip()
    if not text:
        return ValidationResult(False, code="empty_input", message="Пустое описание транзакции")
    if len(text) > MAX_LEN:
        return ValidationResult(False, code="too_long", message=f"Описание длиннее {MAX_LEN} символов")
    if len(_LETTER.findall(text)) < MIN_LETTERS:
        return ValidationResult(False, code="no_letters", message="В описании нет букв — нечего классифицировать")
    return ValidationResult(True, text=text)
