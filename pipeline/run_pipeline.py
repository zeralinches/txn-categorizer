"""Полный прогон: prepare → train → evaluate → validate → publish.

    python -m pipeline.run_pipeline --config configs/candidate.yaml
    python -m pipeline.run_pipeline --config configs/candidate.yaml --no-publish   # режим CI
"""
from __future__ import annotations

import argparse
import sys

from . import evaluate, prepare, publish, train, validate


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--no-publish", action="store_true")
    a = ap.parse_args()
    prepare.run(a.config)
    train.run(a.config)
    evaluate.run(a.config)
    if not validate.run(a.config):
        print("[pipeline] остановлено на quality gate — publish не выполняется")
        sys.exit(1)
    if not a.no_publish:
        publish.run(a.config)


if __name__ == "__main__":
    main()
