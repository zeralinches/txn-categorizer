"""Airflow DAG: prepare → train → evaluate → validate (quality gate) → publish.

Каждый шаг — отдельная CLI-команда проекта, выполняется в окружении проекта (TXNCAT_PYTHON),
поэтому Airflow может жить в своём venv. Конфиг выбирается параметром запуска `config`.

    airflow dags test txn_categorizer_pipeline                                    # candidate
    airflow dags test txn_categorizer_pipeline -c '{"config": "configs/degraded.yaml"}'  # блокировка

Повторы: prepare/train/evaluate идемпотентны (при тех же входах — «up-to-date»), поэтому retry
безопасен. validate не повторяется: gate детерминирован, повтор не изменит решения.
publish выполняется только при успехе validate (trigger_rule=all_success).
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

PROJECT_DIR = os.getenv("TXNCAT_PROJECT_DIR", str(Path(__file__).resolve().parents[1]))
PYTHON = os.getenv("TXNCAT_PYTHON", f"{PROJECT_DIR}/.venv/bin/python")


def step(task_id: str, module: str, **kwargs) -> BashOperator:
    return BashOperator(
        task_id=task_id,
        bash_command=f'cd "{PROJECT_DIR}" && "{PYTHON}" -m pipeline.{module} --config "{{{{ params.config }}}}"',
        **kwargs,
    )


with DAG(
    dag_id="txn_categorizer_pipeline",
    description="Категоризация транзакций: подготовка, обучение, оценка, quality gate, выпуск",
    start_date=datetime(2026, 12, 1),
    schedule=None,  # ручной запуск
    catchup=False,
    max_active_runs=1,  # выпуск пишет в models/releases — не запускаем параллельно
    default_args={"retries": 1, "retry_delay": timedelta(seconds=5)},
    params={"config": Param("configs/candidate.yaml", type="string",
                            description="Путь к конфигу эксперимента относительно корня проекта")},
    tags=["ml", "txn-categorizer"],
) as dag:
    prepare = step("prepare", "prepare")
    train = step("train", "train")
    evaluate = step("evaluate", "evaluate")
    validate = step("validate", "validate", retries=0)
    publish = step("publish", "publish", retries=0)

    prepare >> train >> evaluate >> validate >> publish
