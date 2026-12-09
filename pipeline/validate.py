"""Шаг 4. validate (quality gate): сравнение метрик с порогом из configs/gate.yaml.

Вход:  metrics.json из evaluate, configs/gate.yaml.
Выход: gate.json; код возврата 0 — допуск к выпуску, 1 — версия заблокирована.
"""
from __future__ import annotations

import argparse
import sys

import yaml

from .common import ROOT, atomic_write_json, load_config, read_json, run_dir, setup_mlflow

GATE_PATH = ROOT / "configs" / "gate.yaml"


def check(metrics: dict, gate: dict) -> dict:
    checks = [
        {"name": "eval_version_matches", "value": metrics["eval_version"], "threshold": gate["eval_version"],
         "passed": metrics["eval_version"] == gate["eval_version"]},
        {"name": "eval_accuracy", "value": metrics["eval_accuracy"], "threshold": gate["min_eval_accuracy"],
         "passed": metrics["eval_accuracy"] >= gate["min_eval_accuracy"]},
        {"name": "invalid_handled", "value": metrics["invalid_handled"], "threshold": gate["min_invalid_handled"],
         "passed": metrics["invalid_handled"] >= gate["min_invalid_handled"]},
        {"name": "holdout_macro_f1", "value": metrics["holdout_macro_f1"], "threshold": gate["min_holdout_macro_f1"],
         "passed": metrics["holdout_macro_f1"] >= gate["min_holdout_macro_f1"]},
    ]
    return {"passed": all(c["passed"] for c in checks), "checks": checks}


def run(config: str) -> bool:
    cfg = load_config(config)
    rd = run_dir(cfg)
    metrics = read_json(rd / "metrics.json")
    train_info = read_json(rd / "train.json")
    gate = yaml.safe_load(GATE_PATH.read_text(encoding="utf-8"))
    result = check(metrics, gate)
    result.update({"config_name": cfg["name"], "model_sha256": metrics["model_sha256"],
                   "mlflow_run_id": train_info["mlflow_run_id"], "gate_config": gate})
    atomic_write_json(rd / "gate.json", result)

    mlflow = setup_mlflow()
    with mlflow.start_run(run_id=train_info["mlflow_run_id"]):
        mlflow.set_tag("quality_gate", "passed" if result["passed"] else "blocked")
        mlflow.log_artifact(str(rd / "gate.json"), artifact_path="eval")

    for c in result["checks"]:
        print(f"[validate] {'OK  ' if c['passed'] else 'FAIL'} {c['name']}: {c['value']} (порог {c['threshold']})")
    print(f"[validate] {cfg['name']}: {'PASSED — можно выпускать' if result['passed'] else 'BLOCKED — выпуск запрещён'}")
    return result["passed"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    sys.exit(0 if run(a.config) else 1)


if __name__ == "__main__":
    main()
