"""Выгрузка состояния MLflow (runs + Registry) в artifacts/mlflow/mlflow_export.json.

mlflow.db и mlruns/ не коммитятся (абсолютные пути артефактов), поэтому для проверки
в репозитории хранится эта выгрузка.

    python scripts/export_mlflow.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import mlflow

ROOT = Path(__file__).resolve().parents[1]
KEEP_TAGS = ["git_commit", "git_dirty", "config_name", "config_sha256", "pipeline_key", "data_version", "data_sha256",
             "train_sha256", "eval_version", "eval_sha256", "preprocessing_version", "features_version",
             "model_sha256", "quality_gate", "command", "env.python", "env.scikit-learn", "env.mlflow"]


def main() -> None:
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{ROOT / 'mlflow.db'}"))
    c = mlflow.MlflowClient()
    exp = c.get_experiment_by_name(os.getenv("MLFLOW_EXPERIMENT", "txn-categorizer"))
    out = {"experiment": {"name": exp.name, "experiment_id": exp.experiment_id}, "runs": []}
    for r in c.search_runs([exp.experiment_id], order_by=["attributes.start_time ASC"]):
        arts = []
        for top in c.list_artifacts(r.info.run_id):
            arts += [a.path for a in c.list_artifacts(r.info.run_id, top.path)] if top.is_dir else [top.path]
        out["runs"].append({
            "run_id": r.info.run_id, "run_name": r.info.run_name, "status": r.info.status,
            "tags": {k: r.data.tags.get(k) for k in KEEP_TAGS},
            "params": dict(sorted(r.data.params.items())),
            "metrics": dict(sorted(r.data.metrics.items())),
            "artifacts": sorted(arts),
        })
    rm = c.get_registered_model("txn-categorizer")
    out["registry"] = {"name": rm.name, "aliases": rm.aliases, "versions": [
        {"version": v.version, "run_id": v.run_id, "source": v.source, "tags": v.tags}
        for v in c.search_model_versions("name='txn-categorizer'")]}
    path = ROOT / "artifacts" / "mlflow" / "mlflow_export.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for r in out["runs"]:
        print(r["run_name"], r["run_id"], r["metrics"].get("eval_accuracy"), r["tags"]["quality_gate"])
    print("registry aliases:", out["registry"]["aliases"])


if __name__ == "__main__":
    main()
