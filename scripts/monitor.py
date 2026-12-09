"""Сводка по логам запросов и проверка порогов эксплуатации.

    python scripts/monitor.py --log logs/requests.jsonl [--last 200] [--out artifacts/monitoring/summary.json]

Код возврата 0 — всё в норме, 1 — ALERT.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]


def summarize(records: list[dict], thr: dict) -> dict:
    n = len(records)
    ok = [r for r in records if r["status"] == "ok"]
    lat = [r["latency_ms"] for r in records if r.get("latency_ms") is not None]
    cats = Counter(r["category"] for r in ok)
    s = {
        "requests": n,
        "by_status": dict(Counter(r["status"] for r in records)),
        "by_model_version": dict(Counter(str(r.get("model_version")) for r in records)),
        "error_rate": round(sum(r["http_code"] >= 500 for r in records) / n, 4) if n else 0.0,
        "invalid_rate": round(sum(400 <= r["http_code"] < 500 for r in records) / n, 4) if n else 0.0,
        "low_confidence_rate": round(sum(bool(r.get("low_confidence")) for r in ok) / len(ok), 4) if ok else 0.0,
        "latency_ms_p50": round(float(np.percentile(lat, 50)), 3) if lat else None,
        "latency_ms_p95": round(float(np.percentile(lat, 95)), 3) if lat else None,
        "latency_ms_max": round(max(lat), 3) if lat else None,
        "mean_input_len": round(float(np.mean([r["input_len"] for r in records if r.get("input_len")])), 1)
        if any(r.get("input_len") for r in records) else None,
        "category_share": {k: round(v / len(ok), 3) for k, v in cats.most_common()} if ok else {},
        "error_codes": dict(Counter(r["error_code"] for r in records if r.get("error_code"))),
    }
    alerts = []
    if n < thr["window_min_requests"]:
        alerts.append(f"мало данных: {n} < {thr['window_min_requests']} (пороги не проверяются)")
        s["alerts"], s["status"] = alerts, "INSUFFICIENT_DATA"
        return s
    if s["error_rate"] > thr["max_error_rate"]:
        alerts.append(f"error_rate {s['error_rate']} > {thr['max_error_rate']}")
    if s["invalid_rate"] > thr["max_invalid_rate"]:
        alerts.append(f"invalid_rate {s['invalid_rate']} > {thr['max_invalid_rate']}")
    if s["low_confidence_rate"] > thr["max_low_confidence_rate"]:
        alerts.append(f"low_confidence_rate {s['low_confidence_rate']} > {thr['max_low_confidence_rate']}")
    if s["latency_ms_p95"] and s["latency_ms_p95"] > thr["max_latency_p95_ms"]:
        alerts.append(f"latency_p95 {s['latency_ms_p95']} ms > {thr['max_latency_p95_ms']} ms")
    top = max(s["category_share"].values(), default=0)
    if top > thr["max_category_share"]:
        alerts.append(f"одна категория занимает {top} > {thr['max_category_share']}")
    s["alerts"], s["status"] = alerts, ("ALERT" if alerts else "OK")
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=str(ROOT / "logs" / "requests.jsonl"))
    ap.add_argument("--last", type=int, default=0, help="только последние N записей")
    ap.add_argument("--thresholds", default=str(ROOT / "configs" / "monitoring.yaml"))
    ap.add_argument("--out")
    a = ap.parse_args()
    recs = [json.loads(x) for x in Path(a.log).read_text(encoding="utf-8").splitlines() if x.strip()]
    if a.last:
        recs = recs[-a.last:]
    thr = yaml.safe_load(Path(a.thresholds).read_text(encoding="utf-8"))
    s = summarize(recs, thr)
    text = json.dumps(s, ensure_ascii=False, indent=2)
    print(text)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    sys.exit(1 if s["status"] == "ALERT" else 0)


if __name__ == "__main__":
    main()
