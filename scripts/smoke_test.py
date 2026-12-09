"""Smoke-test запущенного сервиса: /health, /version, один основной запрос, один невалидный.

    python scripts/smoke_test.py --url http://localhost:8000 [--expect-version v2]
"""
from __future__ import annotations

import argparse
import sys
import time

import httpx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--expect-version")
    ap.add_argument("--wait", type=float, default=30, help="сколько секунд ждать старта")
    a = ap.parse_args()

    deadline = time.time() + a.wait
    while True:
        try:
            h = httpx.get(f"{a.url}/health", timeout=2)
            if h.status_code == 200 and h.json()["status"] == "ok":
                break
        except httpx.HTTPError:
            pass
        if time.time() > deadline:
            sys.exit("SMOKE FAIL: /health не отвечает")
        time.sleep(0.5)

    v = httpx.get(f"{a.url}/version", timeout=5).json()
    print(f"/health ok; /version: model_version={v['model_version']} run_id={v.get('mlflow_run_id')} "
          f"commit={str(v.get('git_commit'))[:8]}")
    if a.expect_version and v["model_version"] != a.expect_version:
        sys.exit(f"SMOKE FAIL: ожидалась версия {a.expect_version}, получена {v['model_version']}")

    r = httpx.post(f"{a.url}/predict", json={"text": "PYATEROCHKA 14567 MOSCOW RUS"}, timeout=5)
    body = r.json()
    print(f"/predict -> {r.status_code} {body}")
    if r.status_code != 200 or body["category"] != "groceries":
        sys.exit("SMOKE FAIL: основной запрос")

    r = httpx.post(f"{a.url}/predict", json={"text": ""}, timeout=5)
    print(f"/predict (empty) -> {r.status_code} {r.json()}")
    if r.status_code != 422:
        sys.exit("SMOKE FAIL: пустой ввод должен давать 422")
    print("SMOKE OK")


if __name__ == "__main__":
    main()
