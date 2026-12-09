"""Шаг 2. train: обучение по конфигу + MLflow run (параметры, теги версий, модель).

Вход:  data/processed/... (из prepare), конфиг.
Выход: artifacts/pipeline_runs/<name>/<key>/{model.joblib,train.json}; MLflow run.
"""
from __future__ import annotations

import argparse
import time

import joblib
import pandas as pd

from txncat.features import build_pipeline
from .common import (ROOT, atomic_write_json, command_line, env_info, flatten, git_info, load_config,
                     pipeline_key, processed_dir, read_json, run_dir, setup_mlflow, sha256_file)


def run(config: str, force: bool = False) -> dict:
    cfg = load_config(config)
    rd = run_dir(cfg)
    if (rd / "train.json").exists() and (rd / "model.joblib").exists() and not force:
        info = read_json(rd / "train.json")
        if sha256_file(rd / "model.joblib") == info["model_sha256"]:
            print(f"[train] up-to-date: run_id={info['mlflow_run_id']} ({rd.relative_to(ROOT)})")
            return info

    pdir = processed_dir(cfg)
    if not (pdir / "manifest.json").exists():
        raise SystemExit("[train] нет подготовленных данных — сначала запустите prepare")
    pman = read_json(pdir / "manifest.json")
    train = pd.read_csv(pdir / "train.csv", dtype=str, keep_default_na=False)
    frac = cfg["data"].get("train_fraction", 1.0)
    if frac < 1.0:
        train = train.groupby("category", group_keys=False).sample(frac=frac, random_state=cfg["seed"])

    model = build_pipeline(cfg)
    t0 = time.perf_counter()
    model.fit(train["text"].tolist(), train["category"].tolist())
    fit_sec = time.perf_counter() - t0

    rd.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, rd / "model.joblib")
    model_sha = sha256_file(rd / "model.joblib")

    mlflow = setup_mlflow()
    git = git_info()
    env = env_info()
    tags = {
        **git,
        "config_name": cfg["name"], "config_path": cfg["_config_path"], "config_sha256": cfg["_config_sha"],
        "pipeline_key": pipeline_key(cfg),
        "data_version": cfg["data"]["data_version"], "data_sha256": pman["raw_sha256"],
        "train_sha256": pman["train_sha256"],
        "eval_version": cfg["eval"]["version"], "eval_sha256": sha256_file(ROOT / cfg["eval"]["path"]),
        "preprocessing_version": cfg["preprocessing"]["version"],
        "features_version": cfg["features"]["version"],
        "model_sha256": model_sha,
        "command": command_line(),
        **{f"env.{k}": v for k, v in env.items()},
    }
    with mlflow.start_run(run_name=f"{cfg['name']}-{pipeline_key(cfg)}") as r:
        mlflow.set_tags(tags)
        mlflow.log_params(flatten(cfg))
        mlflow.log_metric("train_rows", len(train))
        mlflow.log_metric("fit_seconds", fit_sec)
        mlflow.log_artifact(str(ROOT / cfg["_config_path"]), artifact_path="config")
        mlflow.log_artifact(str(pdir / "manifest.json"), artifact_path="data")
        mlflow.sklearn.log_model(model, name="model", serialization_format="pickle",
                                 input_example=["PYATEROCHKA 123 MOSCOW"])
        run_id = r.info.run_id

    info = {"mlflow_run_id": run_id, "model_sha256": model_sha, "train_rows": len(train),
            "fit_seconds": round(fit_sec, 3), **tags}
    atomic_write_json(rd / "train.json", info)
    print(f"[train] {cfg['name']}: rows={len(train)} fit={fit_sec:.2f}s run_id={run_id}")
    return info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--force", action="store_true", help="новый MLflow run даже при тех же входах")
    a = ap.parse_args()
    run(a.config, a.force)


if __name__ == "__main__":
    main()
