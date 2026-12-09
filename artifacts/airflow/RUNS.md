# Запуски DAG `txn_categorizer_pipeline` (Airflow 3.1.0, `airflow dags test`, локально)

| # | DAG run | config | prepare | train | evaluate | validate | publish | итог |
|---|---|---|---|---|---|---|---|---|
| 1 | manual__2026-12-09T14:44:34 | baseline  | success | success (новый run `752fa93f…`) | success (acc 0.90) | success | success → **v1** | success |
| 2 | manual__2026-12-09T14:45:00 | candidate | success (up-to-date) | success (новый run `bd77be3b…`) | success (acc 1.00) | success | success → **v2**, champion | success |
| 3 | manual__2026-12-09T14:45:19 | degraded  | success (up-to-date) | success (run `74ab6781…`) | success (acc 0.35) | **failed** (gate BLOCKED) | **upstream_failed** | failed |
| 4 | manual__2026-12-09T14:45:36 | candidate (повтор) | success (up-to-date) | success (up-to-date, тот же run) | success (up-to-date) | success | success («already published as v2 — ничего не меняю») | success |

- Зависимости: `artifacts/airflow/dag_structure.txt`.
- Полные логи: `raw_1_baseline.log`, `raw_2_candidate.log`, `raw_3_degraded.log` (строка
  `Bash command failed. The command returned a non-zero exit code 1` у validate),
  `raw_4_candidate.log`.
- Поведение при повторе: шаги проверяют отпечаток входов и не перезаписывают готовые результаты;
  publish сверяет sha256 модели с уже выпущенными и не создаёт дубликат версии. retry=1 у
  prepare/train/evaluate безопасен по той же причине; у validate retries=0 (gate детерминирован).
