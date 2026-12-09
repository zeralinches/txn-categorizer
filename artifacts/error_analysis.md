# Разбор ошибок (сгенерировано scripts/error_analysis.py)

## 1. Ошибки на eval v1

**baseline**: 18/20 верно

| case | text | expected | predicted | conf |
|---|---|---|---|---|
| e12 | `PYATEROCHK` | groceries | health | 0.1436 |
| e17 | `XQZ7 PLKMN ZZ` | other | health | 0.1436 |

**candidate**: 20/20 верно

## 2. Ошибки v2 на отложенной выборке

| text | expected | v2 | conf |
|---|---|---|---|
| `OPLATA YANDEX*EDA NIZHNIY NOVGO` | restaurants | other | 0.3835 |

## 3. Поведение на сдвиге (зарубежные дескрипторы, нет в обучении)

| text | v2 | v2 conf | v1 | v1 conf |
|---|---|---|---|---|
| `STARBUCKS SEATTLE WA` | subscriptions | 0.47 | health | 0.14 |
| `AMAZON MKTPLACE PMTS` | telecom_utilities | 0.53 | health | 0.14 |
| `NETFLIX.COM` | other | 0.24 | subscriptions | 0.45 |
| `BOLT.EU/O/2312` | other | 0.27 | health | 0.14 |
| `LIDL BERLIN` | marketplaces | 0.50 | health | 0.14 |
| `SHELL 1234 MUNCHEN` | other | 0.30 | health | 0.14 |
| `CARREFOUR CITY PARIS` | groceries | 0.87 | health | 0.14 |
| `BOOKING.COM HOTEL` | other | 0.27 | subscriptions | 0.45 |
| `AIRBNB * HMQ` | other | 0.34 | health | 0.14 |
| `STEAM GAMES` | other | 0.30 | health | 0.14 |
| `ALBERT HEIJN 1012` | other | 0.36 | health | 0.14 |
| `TESCO STORES 2231` | restaurants | 0.69 | health | 0.14 |
| `UBER *TRIP HELP.UBER.COM` | other | 0.34 | transport | 0.56 |
| `MCDONALDS 0453 ISTANBUL` | other | 0.25 | health | 0.14 |
