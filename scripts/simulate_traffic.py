"""Генерация трафика к сервису для демонстрации мониторинга.

    python scripts/simulate_traffic.py --profile normal --n 60
    python scripts/simulate_traffic.py --profile drift  --n 60   # сценарий ухудшения качества

drift — пользователи начали тратить за границей: дескрипторов зарубежных сервисов нет в обучении,
модель всё чаще не уверена → растёт low_confidence_rate → срабатывает ALERT.
"""
from __future__ import annotations

import argparse
import random

import httpx

NORMAL = [
    "PYATEROCHKA 14567 MOSCOW RUS", "YANDEX.GO MOSCOW", "WILDBERRIES ONLINE", "APTEKA 36.6 G MOSKVA",
    "KINOPOISK MOSKVA", "MTS OPLATA SVYAZI", "Оплата в ВкусВилл 312.50 RUB", "YANDEX*5814*EDA",
    "OZON.RU 1999.00 RUB", "MAGNIT MM KAZAN", "DODO PIZZA 123", "MOSMETRO", "LENTA 77", "RIGLA",
    "BEELINE", "LAMODA", "BURGER KING 55", "PEREKRESTOK", "GORZDRAV", "IVI.RU",
]
INVALID = ["", "   ", "12345.00", "OZON " * 60]
DRIFT = [
    "STARBUCKS SEATTLE WA", "AMAZON MKTPLACE PMTS", "NETFLIX.COM", "BOLT.EU/O/2312", "LIDL BERLIN",
    "SHELL 1234 MUNCHEN", "CARREFOUR CITY PARIS", "BOOKING.COM HOTEL", "AIRBNB * HMQ", "STEAM GAMES",
    "ALBERT HEIJN 1012", "TESCO STORES 2231", "UBER *TRIP HELP.UBER.COM", "MCDONALDS 0453 ISTANBUL",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--profile", choices=["normal", "drift"], default="normal")
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    codes: dict[int, int] = {}
    for _ in range(a.n):
        r = rng.random()
        if r < 0.05:
            text = rng.choice(INVALID)
        elif a.profile == "drift" and r < 0.55:
            text = rng.choice(DRIFT)
        else:
            text = rng.choice(NORMAL)
        resp = httpx.post(f"{a.url}/predict", json={"text": text}, timeout=5)
        codes[resp.status_code] = codes.get(resp.status_code, 0) + 1
    print(f"sent {a.n} requests ({a.profile}): {codes}")


if __name__ == "__main__":
    main()
