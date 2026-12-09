"""txncat — категоризация банковских транзакций по текстовому описанию."""

CATEGORIES = [
    "transport",
    "groceries",
    "restaurants",
    "subscriptions",
    "marketplaces",
    "telecom_utilities",
    "health",
]
OTHER = "other"          # ответ при низкой уверенности модели
INVALID = "__invalid__"  # ожидаемый результат eval для невалидного ввода
