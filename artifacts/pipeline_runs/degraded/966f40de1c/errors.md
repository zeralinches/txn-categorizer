# Ошибки на eval v1 — degraded

eval_accuracy = 0.35 (7/20)

| case_id | type | text | expected | predicted | confidence |
|---|---|---|---|---|---|
| e01 | normal | `PYATEROCHKA 14567 MOSCOW RUS` | groceries | telecom_utilities | 0.5837 |
| e02 | normal | `YANDEX.GO MOSCOW` | transport | telecom_utilities | 0.4631 |
| e03 | normal | `WILDBERRIES ONLINE 2399.00 RUB` | marketplaces | transport | 0.7393 |
| e04 | normal | `APTEKA 36.6 G MOSKVA` | health | other | 0.3648 |
| e05 | normal | `KINOPOISK MOSKVA RUS` | subscriptions | groceries | 0.4283 |
| e06 | normal | `MTS OPLATA SVYAZI` | telecom_utilities | other | 0.3231 |
| e07 | normal | `Оплата в ВкусВилл 312.50 RUB` | groceries | transport | 0.6677 |
| e08 | edge | `YANDEX*5814*EDA MOSCOW` | restaurants | telecom_utilities | 0.4363 |
| e11 | edge | `GAZPROMNEFT AZS 112 KAZAN` | transport | other | 0.3879 |
| e12 | edge | `PYATEROCHK` | groceries | other | 0.3151 |
| e13 | edge | `STARS COFFEE ARBAT` | restaurants | subscriptions | 0.4591 |
| e14 | unseen | `CITYMOBIL TAXI` | transport | telecom_utilities | 0.491 |
| e16 | unseen | `KOFEYNYA SURF COFFEE` | restaurants | other | 0.3915 |
