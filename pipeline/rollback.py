"""Откат на предыдущую (или указанную) выпущенную версию.

    python -m pipeline.rollback            # на previous_release текущей версии
    python -m pipeline.rollback --to v1    # на конкретную версию

Меняет models/releases/CURRENT и алиас `champion` в MLflow Registry. После отката
перезапустите сервис (или контейнер с MODEL_VERSION=<версия>) и выполните smoke-test.
"""
from __future__ import annotations

import argparse
import sys

from .common import REGISTERED_MODEL, RELEASES_DIR, atomic_write_text, read_json, setup_mlflow
from .publish import current_release, log_history


def run(to: str | None) -> str:
    cur = current_release()
    if cur is None:
        sys.exit("[rollback] нет текущего выпуска")
    target = to or read_json(RELEASES_DIR / cur / "manifest.json").get("previous_release")
    if not target:
        sys.exit(f"[rollback] у {cur} нет предыдущей версии; укажите --to")
    man_path = RELEASES_DIR / target / "manifest.json"
    if not man_path.exists():
        sys.exit(f"[rollback] версия {target} не найдена")
    man = read_json(man_path)
    atomic_write_text(RELEASES_DIR / "CURRENT", target + "\n")
    try:
        if man.get("registry_version"):
            client = setup_mlflow().MlflowClient()
            client.set_registered_model_alias(REGISTERED_MODEL, "champion", man["registry_version"])
    except Exception as e:
        print(f"[rollback] WARNING: алиас в MLflow не обновлён: {e}")
    log_history(f"rollback {cur} -> {target}")
    print(f"[rollback] CURRENT: {cur} -> {target}. Перезапустите сервис и выполните smoke-test.")
    return target


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--to")
    a = ap.parse_args()
    run(a.to)


if __name__ == "__main__":
    main()
