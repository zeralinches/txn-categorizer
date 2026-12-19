# Паспорт проекта txn-categorizer

## 1. Задача, пользователь, вариант, версия
| | |
|---|---|
| Задача | Описание банковской транзакции → категория расходов (7 классов) + уверенность; при уверенности < порога → `other` |
| Пользователь | Владелец карты в приложении личных финансов; ошибку категории может исправить вручную |
| Вариант | **В** — scikit-learn на CPU, всё локально и бесплатно |
| Версия проекта | выпуск **v2** (`champion`), откат на **v1** (`previous`) |
| Ограничения | только короткие дескрипторы (≤ 200 симв.), русские/латинские; данные синтетические; зарубежные мерчанты вне обучения |

## 2. Репозиторий и версии
| Компонент | Версия |
|---|---|
| Репозиторий | https://github.com/zeralinches/txn-categorizer, тег `submission-v1` (финальный коммит) |
| Код, на котором обучены v1/v2 | commit `49bf825b2f409a0400b59b4df8e48d0775ed54ba` (`git_dirty=False`) |
| Окружение | Python 3.13.18, scikit-learn 1.7.2, numpy 2.3.4, pandas 2.3.3, MLflow 3.5.1, FastAPI 0.120.0; полный список — `requirements.txt`; Airflow 3.1.0 (отдельный venv, Python 3.12) |
| Данные | `data/raw/transactions_v1.csv`, **data v1**, sha256 `3f51b9041d41c238…00bd9`; генератор `data/generate_data.py --seed 42`; 1260 строк → 1254 после дедупликации → train 1003 / test 251 (стратифицированно, seed 42), train sha256 `8767f151…` |
| Eval | `eval/eval_v1.csv`, **eval v1**, 20 случаев, sha256 `c90db58b7ec6b9e4…0066`; рубрика `eval/RUBRIC.md` |
| Модель v1 (baseline) | `configs/baseline.yaml`: предобработка **pp1** (верхний регистр, без цифр), признаки **fv1-word-count** (слова, CountVectorizer), MultinomialNB α=1.0, порог уверенности 0; sha256 модели `789e2782…e794`, 28 КБ |
| Модель v2 (кандидат) | `configs/candidate.yaml`: предобработка **pp2-translit** (+ транслитерация, удаление служебных слов), признаки **fv2-char-tfidf** (char_wb 2–5, TF-IDF, sublinear, min_df 2), LogisticRegression C=10, порог уверенности 0.40; sha256 `ccc3995a…`, 162 КБ |
| Промпт | не применимо (путь В) |

Происхождение восстанавливается из `models/releases/vN/manifest.json` (run ID, commit, sha данных/eval/модели,
версии признаков, окружение) и из тегов MLflow run. Обучение детерминировано: переобучение с теми же входами дало
тот же sha256 модели.

## 3. Качество
- **Главная метрика:** `eval_accuracy` на eval v1. **Порог выпуска** (`configs/gate.yaml`, объявлен до сравнения):
  `eval_accuracy ≥ 0.80` и `invalid_handled = 1.0` и `holdout_macro_f1 ≥ 0.90`.
  Обоснование: не более 4 ошибок из 20; ошибку категории пользователь исправляет сам, а более частые правки неприемлемы.

| Версия | eval_accuracy | normal | edge | unseen | other | invalid | holdout macro-F1 | Gate |
|---|---|---|---|---|---|---|---|---|
| baseline → v1 | **0.90** (18/20) | 1.00 | 0.83 | 1.00 | 0.00 | 1.00 | 0.944 | PASS |
| candidate → v2 | **1.00** (20/20) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.998 | PASS |
| degraded | 0.35 | 0.00 | 0.33 | 0.33 | 1.00 | 1.00 | 0.121 | **BLOCKED** |

**Разобранные ошибки** (`artifacts/error_analysis.md`):
1. `e12 "PYATEROCHK"` (обрезанный банком дескриптор) → baseline: `health` (0.14) вместо `groceries`.
   Слово `PYATEROCHK` отсутствует в словаре, у мешка слов нет ни одного признака, и наивный Байес возвращает
   априорное распределение классов (≈1/7, максимум случайно у `health`). Кандидат опознаёт его по символьным n-граммам `PYATER…`.
2. `e17 "XQZ7 PLKMN ZZ"` (бессмыслица) → baseline: `health` (0.14) вместо `other`. Без порога уверенности
   baseline выдаёт категорию даже на мусор. Кандидат отвечает `other` (уверенность < 0.40).
3. (v2, сдвиг данных) `TESCO STORES 2231` → `restaurants` с уверенностью 0.69, `STARBUCKS SEATTLE WA` → `subscriptions` 0.47.
   Модель уверенно ошибается на зарубежных мерчантах: n-граммы `STO`/`STORE` похожи на `STOLOVAYA`.
   Порог уверенности ловит не все такие случаи, поэтому нужен мониторинг доли `other` и дообучение на данных v2.
4. (v2, holdout) `OPLATA YANDEX*EDA NIZHNIY NOVGO` → `other` (0.38): общий префикс `YANDEX*` и длинный город
   размывают уверенность ниже порога. Это цена порога: ложный `other` вместо ложной категории.

## 4. MLflow
| | |
|---|---|
| Experiment | `txn-categorizer` (id 1), tracking `sqlite:///mlflow.db` |
| Runs | baseline `752fa93f090941ab8ae277256e77015d` · **candidate `bd77be3b46b64a618510378745772386`** · degraded `74ab67811d56404781280d57cbeade38` (тег `quality_gate=blocked`) |
| В каждом run | параметры (весь конфиг), метрики (eval, holdout, latency, размер), теги (`git_commit`, `data_sha256`, `eval_sha256`, `preprocessing_version`, `features_version`, `model_sha256`, `env.*`, `quality_gate`), артефакты `config/`, `data/manifest.json`, `eval/{metrics,predictions,errors,gate,confusion_matrix}`, модель |
| Registry | модель `txn-categorizer`: **version 2** ← run `bd77be3b…` (алиас `champion`), version 1 ← run `752fa93f…` (`previous`) |
| Лог запроса | структурированный JSON-лог с `request_id`, `model_version`, `mlflow_run_id`: `artifacts/service/request_log_sample.jsonl`; приложен к run кандидата (`serving/`) |
| Подтверждение | `artifacts/mlflow/mlflow_export.json`, `artifacts/screenshots/mlflow_*.png` |

## 5. Pipeline и Airflow
- Шаги: `prepare` (схема, дедуп, split, хеши) → `train` (модель + MLflow run) → `evaluate` (eval + holdout + latency)
  → `validate` (gate, код 1 при блокировке) → `publish` (только после PASS: `models/releases/vN`, Registry, `CURRENT`).
- DAG **`txn_categorizer_pipeline`** (`dags/txn_categorizer_pipeline.py`), параметр `config`, ручной запуск.
- Запуски (`artifacts/airflow/RUNS.md`, логи `raw_*.log`, `screenshots/airflow_grid.png`):
  - успешный: `manual__2026-12-09T14:45:00` candidate → все задачи success, выпущена v2;
  - заблокированный: `manual__2026-12-09T14:45:19` degraded → `validate=failed`, `publish=upstream_failed`;
  - повтор: `manual__2026-12-09T14:45:36` candidate → шаги «up-to-date», publish «already published as v2», артефакты не изменены.
- Повтор безопасен: результаты пишутся атомарно в каталог `<config>/<хеш входов>`, publish сверяет sha256 модели.
  У prepare/train/evaluate retries=1; у validate retries=0 (gate детерминирован).

## 6. Сервис, Docker, тесты, CI
- API: `POST /predict` (`{"text": str}` → `request_id, category, confidence, low_confidence, model_version`),
  `GET /health`, `GET /version`. Ошибки: 422 `empty_input`/`no_letters`/`too_long`/`bad_schema`, 413, 500 без traceback.
  Пустой и невалидный ввод модель не вызывает (проверено тестом со счётчиком вызовов).
- Docker-образ: **`txn-categorizer:49bf825`** (label `org.opencontainers.image.revision`), версия модели выбирается `MODEL_VERSION`.
  Smoke-test, healthcheck `healthy`, откат на v1 и возврат на v2: `artifacts/service/docker_smoke_and_rollback.log`.
- Тесты: 34 (`tests/`): health/version, успешный запрос, request_id, невалидный ввод, схема, контролируемая 500,
  отсутствие текста в логах, вредоносный ввод, quality gate (PASS/BLOCK), модель.
- CI: `.github/workflows/ci.yml` — pytest, gate для candidate (должен пройти) и degraded (должен быть заблокирован), сборка образа, smoke-test и откат.
  Зелёный прогон: https://github.com/zeralinches/txn-categorizer/actions/runs/50488219552 (оба задания success, образ собран на `python:3.13-slim`).

## 7. Эксплуатация, откат, ресурсы, безопасность
**Метрики и пороги** (`configs/monitoring.yaml`, `scripts/monitor.py`, ALERT = код 1): error_rate > 2 %,
invalid_rate > 30 %, **low_confidence_rate > 20 %** (главный сигнал качества без разметки), p95 latency > 50 мс,
одна категория > 60 % трафика.
- Нормальный трафик (v2, 82 запроса): p50 1.3 мс, p95 2.3 мс, ошибок 0, low_confidence 0 % → OK (`artifacts/monitoring/summary_normal.json`).
- **Сценарий ухудшения:** пользователи поехали за границу, 50 % трафика — незнакомые мерчанты → low_confidence 26.3 % → **ALERT** (`summary_drift.json`).

**Отложенные истинные ответы:** ручные исправления категории пользователем в приложении (событие «категория изменена»)
сопоставляются с `request_id`/транзакцией. Раз в неделю считается accuracy по исправлениям. Если доля исправлений > 10 % —
разбор, если accuracy по размеченным < 0.80 — откат (если рост ошибок начался с выпуска) или дообучение.

**Реакция и откат:**
1. ALERT → `scripts/monitor.py --last N` и `/version`: связан ли рост с новым выпуском (сравнить `by_model_version`).
2. Если деградация началась после выпуска: `python -m pipeline.rollback` (CURRENT и алиас `champion` → предыдущая версия)
   → перезапуск сервиса / `docker run -e MODEL_VERSION=v1 <тот же образ>` → `scripts/smoke_test.py --expect-version v1`.
   Проверено локально и в Docker (`artifacts/service/rollback_drill_local.log`, `docker_smoke_and_rollback.log`).
3. Если это сдвиг данных (как в сценарии), откат не поможет: v1 без порога уверенности отвечает на те же мерчанты
   `health` 0.14 и только прячет проблему. Нужно разметить новые дескрипторы → data v2 → новый кандидат через gate.

**Ресурсы и стоимость:** обучение < 0.1 с, inference ~0.35 мс (p50 в процессе) и ~1.3 мс через HTTP, модель 162 КБ,
контейнер ~100 МБ RAM, 1 CPU с запасом. Денежная стоимость 0 (нет внешних API). Лимит ввода 200 символов
(1000 — жёсткий предел тела).

**Безопасность и данные:** данные синтетические, персональных данных и секретов в репозитории нет (`.env` в `.gitignore`,
`.env.example` без значений-секретов). Текст транзакции не логируется (только длина), потому что в описаниях бывают ФИО
получателей и номера карт. Тест риска `tests/test_security.py`: XSS, SQL-инъекция, `${jndi:…}`, управляющие символы
и перевод строки (подделка лог-строки), path traversal, «инструкция» в тексте. Ответ 200 или 422, без traceback,
ничего из ввода не попадает в лог. Контейнер работает от непривилегированного пользователя (uid 10001).

## 8. Как проверить
```bash
pip install -r requirements.txt && python -m pytest -q
python -m pipeline.run_pipeline --config configs/candidate.yaml --no-publish   # PASS
python -m pipeline.run_pipeline --config configs/degraded.yaml --no-publish    # BLOCKED, код 1
bash scripts/ops_demo.sh                                                       # сервис, мониторинг, откат
docker build -t txn-categorizer:local . && docker run -d -p 8000:8000 txn-categorizer:local && python scripts/smoke_test.py
```
Диагностика: README → «Типичные сбои»; логи запросов `logs/requests.jsonl` / `docker logs`; история выпусков `models/releases/HISTORY.log`.
