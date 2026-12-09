"""Генератор синтетического обучающего набора банковских описаний транзакций.

Данные полностью синтетические: названия публичных сетей + случайный шум
(префиксы эквайринга, город, номер точки, сумма, обрезка, опечатки).
Никаких реальных выписок и персональных данных.

Запуск (детерминирован по seed):
    python data/generate_data.py --seed 42 --n-per-class 180 --out data/raw/transactions_v1.csv
"""
from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

MERCHANTS: dict[str, list[str]] = {
    "transport": [
        "YANDEX.GO", "YANDEX*GO", "YANDEX GO TAXI", "UBER RUSSIA", "DELIMOBIL", "BELKACAR",
        "YANDEX DRIVE", "MOSMETRO", "METRO MOSKVA", "TROIKA POPOLNENIE", "MOSGORTRANS",
        "RZD BILETY", "AEROEXPRESS", "TAXI MAXIM", "GAZPROMNEFT AZS", "LUKOIL AZS",
        "WHOOSH SAMOKAT", "TAXI", "ТАКСИ", "МОСМЕТРО", "ЯНДЕКС ТАКСИ", "AZS ROSNEFT",
    ],
    "groceries": [
        "PYATEROCHKA", "ПЯТЕРОЧКА", "MAGNIT MM", "МАГНИТ", "PEREKRESTOK", "VKUSVILL", "ВКУСВИЛЛ",
        "AUCHAN", "LENTA", "DIXY", "VERNYI", "METRO CASH AND CARRY", "SPAR",
        "SUPERMARKET", "PRODUKTY", "ПРОДУКТЫ", "AZBUKA VKUSA", "MAGAZIN PRODUKTY",
    ],
    "restaurants": [
        "KFC", "VKUSNO I TOCHKA", "BURGER KING", "SHOKOLADNITSA", "COFFEE LIKE", "STARS COFFEE",
        "DODO PIZZA", "YANDEX*EDA", "YANDEX EDA", "DELIVERY CLUB", "TANUKI", "KAFE", "RESTORAN",
        "STOLOVAYA", "TEREMOK", "КАФЕ", "РЕСТОРАН", "COFFEE", "KOFEYNYA",
    ],
    "subscriptions": [
        "YANDEX*PLUS", "YANDEX PLUS", "KINOPOISK", "IVI.RU", "OKKO", "START.RU", "APPLE.COM/BILL",
        "GOOGLE *YOUTUBE", "GOOGLE PLAY", "VK MUSIC", "LITRES", "PREMIER.ONE", "PODPISKA",
        "ПОДПИСКА", "SUBSCRIPTION",
    ],
    "marketplaces": [
        "WILDBERRIES", "WB", "OZON", "OZON.RU", "AVITO", "LAMODA", "ALIEXPRESS", "YANDEX MARKET",
        "MEGAMARKET", "DNS SHOP", "MVIDEO", "ELDORADO", "LEROY MERLIN", "ВАЙЛДБЕРРИЗ", "ОЗОН",
    ],
    "telecom_utilities": [
        "MTS", "BEELINE", "MEGAFON", "TELE2", "ROSTELECOM", "MOSENERGOSBYT", "ZHKU",
        "OPLATA ZHKU", "MOSVODOKANAL", "DOM.RU", "MGTS", "GOSUSLUGI ZHKH", "МТС", "ЖКУ",
        "OPLATA SVYAZI", "MOBILNAYA SVYAZ",
    ],
    "health": [
        "APTEKA 36.6", "RIGLA", "GORZDRAV", "APTEKA ASNA", "EAPTEKA", "INVITRO", "HELIX", "KDL",
        "MEDSI", "SM-KLINIKA", "STOMATOLOGIYA", "DOKTOR RYADOM", "APTEKA", "АПТЕКА", "KLINIKA",
    ],
}

PREFIXES = ["", "", "", "POS ", "ONLINE ", "SBP ", "OPLATA ", "Оплата в ", "PURCHASE "]
CITIES = ["MOSCOW RUS", "MOSKVA", "G MOSKVA", "SANKT-PETERBU", "KAZAN", "EKATERINBURG",
          "NOVOSIBIRSK", "NIZHNIY NOVGO", "", "", "RUS"]


def _noise(name: str, rng: random.Random) -> str:
    r = rng.random()
    if r < 0.08 and len(name) > 6:  # опечатка: пропуск символа
        i = rng.randrange(1, len(name) - 1)
        name = name[:i] + name[i + 1:]
    elif r < 0.14 and len(name) > 8:  # обрезка дескриптора банком
        name = name[: rng.randint(6, len(name) - 1)]
    if rng.random() < 0.15:
        name = name.lower() if rng.random() < 0.5 else name.title()
    return name


def make_descriptor(merchant: str, rng: random.Random) -> str:
    parts = [rng.choice(PREFIXES) + _noise(merchant, rng)]
    if rng.random() < 0.4:
        parts.append(str(rng.randint(1, 99999)))
    city = rng.choice(CITIES)
    if city:
        parts.append(city)
    if rng.random() < 0.3:
        parts.append(f"{rng.randint(50, 15000)}.{rng.randint(0, 99):02d} RUB")
    if rng.random() < 0.2:
        parts.append(f"*{rng.randint(1000, 9999)}")
    return " ".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--n-per-class", type=int, default=180)
    ap.add_argument("--out", default="data/raw/transactions_v1.csv")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    rows = []
    for category, merchants in MERCHANTS.items():
        for _ in range(args.n_per_class):
            rows.append({"text": make_descriptor(rng.choice(merchants), rng), "category": category})
    rng.shuffle(rows)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["text", "category"])
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows -> {out}")


if __name__ == "__main__":
    main()
