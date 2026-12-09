"""Разбор ошибок выпущенных версий: eval-ошибки, ошибки на отложенной выборке и поведение на сдвиге.

    python scripts/error_analysis.py > artifacts/error_analysis.md
"""
from __future__ import annotations

import glob
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.simulate_traffic import DRIFT  # noqa: E402
from txncat.predictor import SklearnPredictor  # noqa: E402


def main() -> None:
    rel = ROOT / "models" / "releases"
    v1, v2 = SklearnPredictor.load(rel / "v1"), SklearnPredictor.load(rel / "v2")
    print("# Разбор ошибок (сгенерировано scripts/error_analysis.py)\n")

    print("## 1. Ошибки на eval v1\n")
    for name in ["baseline", "candidate"]:
        pred = pd.read_csv(glob.glob(str(ROOT / f"artifacts/pipeline_runs/{name}/*/predictions.csv"))[0],
                           keep_default_na=False)
        err = pred[pred["correct"].astype(str) == "False"]
        print(f"**{name}**: {len(pred) - len(err)}/{len(pred)} верно\n")
        if len(err):
            print("| case | text | expected | predicted | conf |\n|---|---|---|---|---|")
            for e in err.itertuples():
                print(f"| {e.case_id} | `{e.text}` | {e.expected} | {e.predicted} | {e.confidence} |")
            print()

    print("## 2. Ошибки v2 на отложенной выборке\n")
    test = pd.read_csv(glob.glob(str(ROOT / "data/processed/*/test.csv"))[0], keep_default_na=False)
    print("| text | expected | v2 | conf |\n|---|---|---|---|")
    for t, y in zip(test.text, test.category):
        q = v2.predict(t)
        if q.category != y:
            print(f"| `{t}` | {y} | {q.category} | {q.confidence} |")

    print("\n## 3. Поведение на сдвиге (зарубежные дескрипторы, нет в обучении)\n")
    print("| text | v2 | v2 conf | v1 | v1 conf |\n|---|---|---|---|---|")
    for t in DRIFT:
        a, b = v2.predict(t), v1.predict(t)
        print(f"| `{t}` | {a.category} | {a.confidence:.2f} | {b.category} | {b.confidence:.2f} |")


if __name__ == "__main__":
    main()
