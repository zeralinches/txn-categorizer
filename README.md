# txn-categorizer — категория транзакции по описанию

Итоговый проект по жизненному циклу ML-моделей. **Путь В**: компактная модель scikit-learn,
всё выполняется локально на CPU, без платных API, ключей и GPU.

**Задача.** Банковское описание транзакции (`"YANDEX*5814*EDA MOSCOW"`, `"Оплата в ВкусВилл 312.50 RUB"`)
→ категория расходов и уверенность модели. Категории: `transport`, `groceries`, `restaurants`,
`subscriptions`, `marketplaces`, `telecom_utilities`, `health`; при низкой уверенности возвращается `other`.

**Пользователь.** Владелец карты в приложении личных финансов: категория присваивается автоматически,
ошибку можно поправить вручную, но частые исправления раздражают и портят аналитику расходов.

Паспорт проекта со всеми версиями, run ID и результатами: [`project_passport.md`](project_passport.md).

---

## Архитектура

```
data/generate_data.py ──► data/raw/transactions_v1.csv (синтетика, seed=42, в Git)
                                   │
            ┌──────────────── pipeline (CLI-шаги, Airflow DAG dags/txn_categorizer_pipeline.py) ───────────────┐
            │ prepare ──► train ──► evaluate ──► validate (quality gate) ──► publish                           │
            │ split/хеши   MLflow run   eval v1 +      configs/gate.yaml        models/releases/vN + Registry   │
            │              + модель     holdout        PASS / BLOCK             алиасы champion / previous      │
            └───────────────────────────────────────────────────────────────────────────────────────────────────┘
                                   │
models/releases/{v1,v2,CURRENT} ──► FastAPI (app/) ──► JSON-лог запросов ──► scripts/monitor.py (пороги, ALERT)
                                   └─► Docker-образ (MODEL_VERSION выбирает версию; откат = другая версия + smoke-test)
```

| Каталог | Назначение |
|---|---|
| `txncat/` | ядро: валидация ввода, предобработка/признаки, адаптер модели (`SklearnPredictor`, `StubPredictor`) |
| `app/` | FastAPI: `POST /predict`, `GET /health`, `GET /version`, request_id, JSON-логи |
| `pipeline/` | шаги `prepare/train/evaluate/validate/publish`, `run_pipeline`, `rollback` |
| `dags/` | один Airflow DAG |
| `configs/` | `baseline.yaml`, `candidate.yaml`, `degraded.yaml` (намеренно плохая), `gate.yaml`, `monitoring.yaml` |
| `eval/` | `eval_v1.csv` (20 случаев), `RUBRIC.md` (рубрика, порог, история версий) |
| `models/releases/` | выпущенные версии (модель + `manifest.json` с происхождением), `CURRENT`, `HISTORY.log` |
| `tests/` | API, ошибки ввода, безопасность, quality gate, модель |
| `scripts/` | smoke-test, симуляция трафика, мониторинг, демонстрация эксплуатации, разбор ошибок |
| `artifacts/` | отчёты без секретов: метрики, gate, логи Airflow, выгрузка MLflow, скриншоты, мониторинг |

## Требования к компьютеру

- Linux/macOS/WSL, Python **3.13**, ~1.5 ГБ на диске под окружение (MLflow тяжёлый), 2 ГБ RAM.
- Docker — для сборки образа (сервису хватает ~100 МБ RAM).
- Airflow ставится **в отдельное окружение** на Python 3.12 (у него свои ограничения зависимостей).
- GPU, ключи API и облако не нужны. Сервис, MLflow UI и Airflow можно запускать по очереди.

## Установка

```bash
git clone <repo> txn-categorizer && cd txn-categorizer
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # полный зафиксированный набор (pip freeze)
cp .env.example .env                     # секретов нет; переменные описаны в файле
```

Данные и модели в репозитории: `data/raw/transactions_v1.csv` (синтетика) и `models/releases/v{1,2}` (160 КБ).
Перегенерировать данные (результат побайтно тот же, sha256 `3f51b904…`):
```bash
python data/generate_data.py --seed 42 --n-per-class 180 --out data/raw/transactions_v1.csv
```

## Команды

### Тесты
```bash
python -m pytest -q        # 34 теста: API, ошибки ввода, безопасность, quality gate, модель
```

### Pipeline и оценка качества
```bash
# полный прогон: prepare → train → evaluate → validate → publish
python -m pipeline.run_pipeline --config configs/candidate.yaml
# только оценка + gate, без выпуска (так работает CI)
python -m pipeline.run_pipeline --config configs/candidate.yaml --no-publish
# блокировка: испорченная версия не проходит gate, код возврата 1
python -m pipeline.run_pipeline --config configs/degraded.yaml
# по шагам
python -m pipeline.prepare  --config configs/candidate.yaml
python -m pipeline.train    --config configs/candidate.yaml     # --force: новый MLflow run
python -m pipeline.evaluate --config configs/candidate.yaml
python -m pipeline.validate --config configs/candidate.yaml     # 0 = PASS, 1 = BLOCK
python -m pipeline.publish  --config configs/candidate.yaml     # без успешного gate: REFUSED, код 2
```
Результаты запуска: `artifacts/pipeline_runs/<config>/<key>/` (`metrics.json`, `predictions.csv`, `errors.md`,
`confusion_matrix_holdout.csv`, `gate.json`, `train.json`). `key` — хеш конфига, данных и eval:
повторный запуск с теми же входами пишет «up-to-date» и ничего не перезаписывает, а publish
не создаёт дубликат версии (сверка sha256 модели).
После чистого клонирования файла `model.joblib` в каталоге запуска нет (он не коммитится), поэтому train
создаст новый MLflow run и обновит `train.json`/`gate.json`. Обучение детерминировано: sha256 модели совпадает
с выпущенной v2 (`ccc3995a…`), это проверено на чистом клоне.

### MLflow
```bash
mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000     # http://localhost:5000
```
Experiment `txn-categorizer`: run на каждый конфиг (параметры, метрики, теги версий кода/данных/eval/признаков,
артефакты оценки, модель). Registry: модель `txn-categorizer`, алиасы `champion` (текущая) и `previous`.
`mlflow.db` и `mlruns/` не коммитятся; выгрузка состояния — `artifacts/mlflow/mlflow_export.json`,
скриншоты — `artifacts/screenshots/`.

### Airflow
```bash
python3.12 -m venv ~/airflow-venv
~/airflow-venv/bin/pip install "apache-airflow==3.1.0" \
  --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.1.0/constraints-3.12.txt
export AIRFLOW_HOME=$PWD/airflow_home AIRFLOW__CORE__DAGS_FOLDER=$PWD/dags AIRFLOW__CORE__LOAD_EXAMPLES=False
export TXNCAT_PYTHON=$PWD/.venv/bin/python            # шаги выполняются в окружении проекта
~/airflow-venv/bin/airflow db migrate
~/airflow-venv/bin/airflow dags test txn_categorizer_pipeline -c '{"config": "configs/candidate.yaml"}'
~/airflow-venv/bin/airflow dags test txn_categorizer_pipeline -c '{"config": "configs/degraded.yaml"}'  # validate=failed, publish=upstream_failed
# UI (необязательно): AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_ALL_ADMINS=True ~/airflow-venv/bin/airflow api-server --port 8080
```
Подтверждения запусков: `artifacts/airflow/RUNS.md`, логи `artifacts/airflow/raw_*.log`, скриншот `artifacts/screenshots/airflow_grid.png`.

### Сервис
```bash
uvicorn app.main:app --port 8000 --env-file .env
python scripts/smoke_test.py --url http://localhost:8000 --expect-version v2
```

### Docker
```bash
docker build --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t txn-categorizer:$(git rev-parse --short HEAD) .
docker run -d --name svc -p 8000:8000 txn-categorizer:<tag>                 # версия из models/releases/CURRENT
python scripts/smoke_test.py --expect-version v2
# откат без пересборки: тот же образ, другая версия модели
docker rm -f svc && docker run -d --name svc -p 8000:8000 -e MODEL_VERSION=v1 txn-categorizer:<tag>
python scripts/smoke_test.py --expect-version v1
```
За корпоративным прокси с собственным CA: `docker build --secret id=pip_ca,src=/path/to/ca.crt ...`.

## API

```bash
curl -s localhost:8000/predict -H 'Content-Type: application/json' -d '{"text": "YANDEX*5814*EDA MOSCOW"}'
# {"request_id":"…","category":"restaurants","confidence":0.7439,"low_confidence":false,"model_version":"v2"}

curl -s localhost:8000/predict -H 'Content-Type: application/json' -d '{"text": "   "}'
# 422 {"request_id":"…","error":{"code":"empty_input","message":"Пустое описание транзакции"}}

curl -s localhost:8000/health    # {"status":"ok","model_version":"v2"}
curl -s localhost:8000/version   # версия выпуска, mlflow_run_id, git_commit, версии данных/eval/признаков, метрики
```

| Код | Когда | Модель вызывается? |
|---|---|---|
| 200 | успешная классификация (`other` при уверенности ниже порога) | да |
| 422 `empty_input` / `no_letters` / `too_long` | пустой ввод, нет букв, длиннее 200 символов | **нет** |
| 422 `bad_schema` | нет поля `text`, не строка, не JSON | нет |
| 413 `payload_too_large` | длиннее 1000 символов | нет |
| 500 `internal_error` | исключение внутри; traceback пользователю не отдаётся | — |

Заголовок `X-Request-ID` принимается от клиента (или генерируется) и возвращается в ответе.

## CI

`.github/workflows/ci.yml` (GitHub Actions) при каждом push:
1. `pip install -r requirements.txt` → `pytest` (модель в API-тестах подменена `StubPredictor`);
2. quality gate: кандидат должен пройти, `degraded` должен быть заблокирован (иначе CI падает);
3. сборка Docker-образа и smoke-test текущей версии и отката (`MODEL_VERSION=v1`).

Нет сетевых вызовов модели, ключей, скачивания больших моделей и GPU.

## Логи и мониторинг

Каждый запрос пишет JSON-строку в `logs/requests.jsonl` (и в stdout контейнера):
`ts, request_id, status, http_code, latency_ms, model_version, mlflow_run_id, input_len, category,
confidence, low_confidence, error_code`. **Текст транзакции не логируется** (там бывают ФИО и номера карт).

```bash
python scripts/monitor.py --log logs/requests.jsonl --last 200     # сводка + пороги, код 1 = ALERT
bash scripts/ops_demo.sh      # сервис → нормальный трафик → сдвиг (ALERT) → откат v2→v1 → возврат на v2
python scripts/error_analysis.py > artifacts/error_analysis.md
```
Пороги — `configs/monitoring.yaml`. Главный сигнал качества без разметки — доля ответов `other`
(`low_confidence_rate > 0.20` → ALERT).

## Типичные сбои

| Симптом | Причина и решение |
|---|---|
| `ImportError: FallbackAsyncAdaptedQueuePool` при запуске MLflow | установлен SQLAlchemy 2.1; ставьте строго `requirements.txt` (SQLAlchemy 2.0.44) |
| `[train] нет подготовленных данных` | сначала `pipeline.prepare` (или `run_pipeline`) |
| `[publish] REFUSED` | gate не пройден или модель изменилась после проверки — это защита, а не ошибка |
| Сервис не стартует: `FileNotFoundError …/CURRENT` | нет выпуска: запустите pipeline с publish или задайте `MODEL_VERSION=v2` |
| `PermissionError` на модели в контейнере | файлы релиза с правами 0600; исправлено в `pipeline/common.py` (0644) |
| Airflow: задачи падают с `No such file …/.venv/bin/python` | задайте `TXNCAT_PYTHON` и `TXNCAT_PROJECT_DIR` |
| `docker build` не может скачать пакеты за прокси | `--secret id=pip_ca,src=<CA прокси>` и `--build-arg HTTPS_PROXY=…` |

## Известные ограничения

- Данные синтетические: отложенная выборка лёгкая (macro-F1 0.998), реальное качество оценивается по eval
  и по сдвигу. На зарубежных дескрипторах v2 часто не уверена, а иногда уверенно ошибается (TESCO → restaurants, 0.69),
  см. `artifacts/error_analysis.md`.
- Eval из 20 случаев: одна ошибка меняет accuracy на 5 п.п.; порог 0.80 — учебный.
- Порог уверенности 0.40 выбран заранее, без подбора на eval.
- Модели и Docker-образ проверены в облачной песочнице, где Docker Hub закрыт: образ собирался из того же
  Dockerfile с локальной сборкой CPython 3.13 вместо `python:3.13-slim` (`--build-arg BASE_IMAGE=…`).
  С официальной базой образ собирается и проходит smoke-test в CI ([прогон](https://github.com/zeralinches/txn-categorizer/actions/runs/50488219552)).
- Модели v1/v2 обучены на коммите `49bf825`; последующие коммиты меняют только документацию,
  скрипты отчётов и формат тега `command` в MLflow, на модель они не влияют.
