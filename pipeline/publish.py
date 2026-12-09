"""Шаг 5. publish: выпуск версии, прошедшей quality gate.

Вход:  gate.json (passed=true), model.joblib, metrics.json, train.json.
Выход: models/releases/vN/{model.joblib,manifest.json}, models/releases/CURRENT,
       версия в MLflow Model Registry с алиасом `champion` (предыдущая получает `previous`).

Публикация идемпотентна: если модель с тем же sha256 уже выпущена, новая версия не создаётся.
Без успешного gate.json выпуск невозможен (код возврата 2).
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone

from .common import (REGISTERED_MODEL, RELEASES_DIR, ROOT, atomic_copy, atomic_write_json, atomic_write_text,
                     load_config, read_json, run_dir, setup_mlflow, sha256_file)


def current_release() -> str | None:
    p = RELEASES_DIR / "CURRENT"
    return p.read_text().strip() if p.exists() else None


def list_releases() -> list[dict]:
    out = []
    for d in sorted(RELEASES_DIR.glob("v*/manifest.json"), key=lambda p: int(p.parent.name[1:])):
        out.append(read_json(d))
    return out


def log_history(line: str) -> None:
    RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    with (RELEASES_DIR / "HISTORY.log").open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {line}\n")


def ensure_registry(manifest: dict) -> str | None:
    """Регистрирует run в MLflow Registry (если ещё нет версии с этим sha) и ставит алиасы."""
    try:
        mlflow = setup_mlflow()
        client = mlflow.MlflowClient()
        try:
            client.get_registered_model(REGISTERED_MODEL)
        except Exception:
            client.create_registered_model(REGISTERED_MODEL, description="Категория транзакции по описанию")
        existing = [mv for mv in client.search_model_versions(f"name='{REGISTERED_MODEL}'")
                    if mv.tags.get("model_sha256") == manifest["model_sha256"]]
        if existing:
            mv = existing[0]
        else:
            mv = mlflow.register_model(f"runs:/{manifest['mlflow_run_id']}/model", REGISTERED_MODEL,
                                       tags={"model_sha256": manifest["model_sha256"],
                                             "release_version": manifest["release_version"],
                                             "config_name": manifest["config_name"]})
        try:
            prev = client.get_model_version_by_alias(REGISTERED_MODEL, "champion")
            if prev.version != mv.version:
                client.set_registered_model_alias(REGISTERED_MODEL, "previous", prev.version)
        except Exception:
            pass
        client.set_registered_model_alias(REGISTERED_MODEL, "champion", mv.version)
        client.set_model_version_tag(REGISTERED_MODEL, mv.version, "release_version", manifest["release_version"])
        return str(mv.version)
    except Exception as e:  # реестр недоступен — выпуск по файлам всё равно консистентен
        print(f"[publish] WARNING: MLflow Registry недоступен: {e}")
        return None


def run(config: str) -> dict:
    cfg = load_config(config)
    rd = run_dir(cfg)
    gate_path = rd / "gate.json"
    if not gate_path.exists() or not read_json(gate_path).get("passed"):
        print("[publish] REFUSED: нет успешного quality gate для этой версии")
        sys.exit(2)
    gate = read_json(gate_path)
    model_sha = sha256_file(rd / "model.joblib")
    if model_sha != gate["model_sha256"]:
        print("[publish] REFUSED: модель изменилась после проверки gate")
        sys.exit(2)

    for m in list_releases():
        if m["model_sha256"] == model_sha:
            reg = ensure_registry(m)
            if reg and m.get("registry_version") != reg:
                m["registry_version"] = reg
                atomic_write_json(RELEASES_DIR / m["release_version"] / "manifest.json", m)
            print(f"[publish] already published as {m['release_version']} — ничего не меняю")
            return m

    train_info = read_json(rd / "train.json")
    metrics = read_json(rd / "metrics.json")
    existing = list_releases()
    version = f"v{(max(int(m['release_version'][1:]) for m in existing) + 1) if existing else 1}"
    target = RELEASES_DIR / version
    manifest = {
        "release_version": version,
        "previous_release": current_release(),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config_name": cfg["name"], "config_path": cfg["_config_path"], "config_sha256": cfg["_config_sha"],
        "mlflow_run_id": train_info["mlflow_run_id"],
        "model_sha256": model_sha,
        "confidence_threshold": cfg["confidence_threshold"],
        "git_commit": train_info["git_commit"], "git_dirty": train_info["git_dirty"],
        "data_version": train_info["data_version"], "data_sha256": train_info["data_sha256"],
        "eval_version": train_info["eval_version"], "eval_sha256": train_info["eval_sha256"],
        "preprocessing_version": train_info["preprocessing_version"],
        "features_version": train_info["features_version"],
        "env": {k[4:]: v for k, v in train_info.items() if k.startswith("env.")},
        "metrics": {k: metrics[k] for k in ["eval_accuracy", "invalid_handled", "holdout_macro_f1",
                                            "latency_ms_p95_single", "model_size_kb"]},
    }
    atomic_copy(rd / "model.joblib", target / "model.joblib")
    manifest["registry_version"] = ensure_registry(manifest)
    atomic_write_json(target / "manifest.json", manifest)  # manifest последним: релиз «появляется» целиком
    atomic_write_text(RELEASES_DIR / "CURRENT", version + "\n")
    log_history(f"publish {version} (config={cfg['name']}, run={train_info['mlflow_run_id']}, "
                f"prev={manifest['previous_release']})")
    print(f"[publish] released {version} (registry v{manifest['registry_version']}, alias champion); "
          f"previous={manifest['previous_release']}")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    run(a.config)


if __name__ == "__main__":
    main()
