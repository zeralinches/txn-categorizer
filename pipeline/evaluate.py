"""Шаг 3. evaluate: eval-набор (главная метрика) + отложенная выборка (санитарная) + ресурсы.

Вход:  model.joblib и train.json из train, eval/eval_vN.csv, data/processed/.../test.csv.
Выход: metrics.json, predictions.csv, confusion_matrix.csv, errors.md в каталоге запуска; метрики в MLflow.
"""
from __future__ import annotations

import argparse
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

from txncat import CATEGORIES, INVALID, OTHER
from txncat.predictor import SklearnPredictor, classify
from .common import (ROOT, atomic_write_json, atomic_write_text, load_config, processed_dir, read_json,
                     run_dir, setup_mlflow, sha256_file)


def run(config: str, force: bool = False) -> dict:
    cfg = load_config(config)
    rd = run_dir(cfg)
    train_info = read_json(rd / "train.json")
    if (rd / "metrics.json").exists() and not force:
        m = read_json(rd / "metrics.json")
        if m.get("model_sha256") == train_info["model_sha256"]:
            print(f"[evaluate] up-to-date: eval_accuracy={m['eval_accuracy']}")
            return m

    model = joblib.load(rd / "model.joblib")
    predictor = SklearnPredictor(model, cfg["confidence_threshold"], version=cfg["name"],
                                 run_id=train_info["mlflow_run_id"])

    # --- eval-набор
    ev = pd.read_csv(ROOT / cfg["eval"]["path"], dtype=str, keep_default_na=False)
    rows, lat = [], []
    for r in ev.itertuples():
        t0 = time.perf_counter()
        status, pred, code = classify(predictor, r.text)
        lat.append((time.perf_counter() - t0) * 1000)
        predicted = INVALID if status == "invalid" else pred.category
        rows.append({"case_id": r.case_id, "case_type": r.case_type, "text": r.text[:60],
                     "expected": r.expected, "predicted": predicted,
                     "confidence": None if pred is None else pred.confidence,
                     "error_code": code, "correct": predicted == r.expected})
    pr = pd.DataFrame(rows)
    by_type = pr.groupby("case_type")["correct"].mean().round(4).to_dict()
    inv = pr[pr["expected"] == INVALID]

    # --- отложенная выборка
    test = pd.read_csv(processed_dir(cfg) / "test.csv", dtype=str, keep_default_na=False)
    t0 = time.perf_counter()
    hp = [p.category for p in predictor.predict_many(test["text"].tolist())]
    batch_ms = (time.perf_counter() - t0) * 1000 / max(len(test), 1)
    labels = CATEGORIES + [OTHER]
    cm = confusion_matrix(test["category"], hp, labels=labels)

    metrics = {
        "model_sha256": train_info["model_sha256"],
        "eval_version": cfg["eval"]["version"], "eval_sha256": sha256_file(ROOT / cfg["eval"]["path"]),
        "eval_cases": len(pr),
        "eval_accuracy": round(float(pr["correct"].mean()), 4),
        "invalid_handled": round(float(inv["correct"].mean()), 4) if len(inv) else 1.0,
        **{f"eval_acc_{k}": v for k, v in by_type.items()},
        "holdout_accuracy": round(float(accuracy_score(test["category"], hp)), 4),
        "holdout_macro_f1": round(float(f1_score(test["category"], hp, labels=CATEGORIES, average="macro",
                                                 zero_division=0)), 4),
        "holdout_other_share": round(float(np.mean([p == OTHER for p in hp])), 4),
        "latency_ms_p50_single": round(float(np.percentile(lat, 50)), 3),
        "latency_ms_p95_single": round(float(np.percentile(lat, 95)), 3),
        "latency_ms_per_item_batch": round(batch_ms, 4),
        "model_size_kb": round((rd / "model.joblib").stat().st_size / 1024, 1),
    }

    pr.to_csv(rd / "predictions.csv", index=False)
    pd.DataFrame(cm, index=labels, columns=labels).to_csv(rd / "confusion_matrix_holdout.csv")
    errs = pr[~pr["correct"]]
    md = [f"# Ошибки на eval {cfg['eval']['version']} — {cfg['name']}", "",
          f"eval_accuracy = {metrics['eval_accuracy']} ({int(pr['correct'].sum())}/{len(pr)})", "",
          "| case_id | type | text | expected | predicted | confidence |", "|---|---|---|---|---|---|"]
    md += [f"| {e.case_id} | {e.case_type} | `{e.text}` | {e.expected} | {e.predicted} | {e.confidence} |"
           for e in errs.itertuples()]
    atomic_write_text(rd / "errors.md", "\n".join(md) + "\n")
    atomic_write_json(rd / "metrics.json", metrics)

    mlflow = setup_mlflow()
    with mlflow.start_run(run_id=train_info["mlflow_run_id"]):
        mlflow.log_metrics({k: v for k, v in metrics.items() if isinstance(v, (int, float))})
        for f in ["metrics.json", "predictions.csv", "confusion_matrix_holdout.csv", "errors.md"]:
            mlflow.log_artifact(str(rd / f), artifact_path="eval")
    print(f"[evaluate] {cfg['name']}: eval_accuracy={metrics['eval_accuracy']} "
          f"invalid_handled={metrics['invalid_handled']} holdout_macro_f1={metrics['holdout_macro_f1']}")
    return metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    run(a.config, a.force)


if __name__ == "__main__":
    main()
