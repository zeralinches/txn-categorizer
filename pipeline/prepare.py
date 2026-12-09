"""Шаг 1. prepare: проверка схемы сырых данных, дедупликация, стратифицированный split.

Вход:  data.raw_path из конфига.
Выход: data/processed/<data_version>-<key>/{train.csv,test.csv,manifest.json}.
Повторный запуск с теми же входами ничего не перезаписывает (up-to-date).
"""
from __future__ import annotations

import argparse
import shutil
import tempfile
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from txncat import CATEGORIES
from .common import ROOT, atomic_write_json, load_config, processed_dir, read_json, sha256_file


def run(config: str, force: bool = False) -> Path:
    cfg = load_config(config)
    out = processed_dir(cfg)
    raw = ROOT / cfg["data"]["raw_path"]
    if (out / "manifest.json").exists() and not force:
        print(f"[prepare] up-to-date: {out.relative_to(ROOT)}")
        return out

    df = pd.read_csv(raw, dtype=str, keep_default_na=False)
    if list(df.columns) != ["text", "category"]:
        raise SystemExit(f"[prepare] неверная схема: {list(df.columns)}")
    unknown = set(df["category"]) - set(CATEGORIES)
    if unknown:
        raise SystemExit(f"[prepare] неизвестные категории: {unknown}")
    n_raw = len(df)
    df["text"] = df["text"].str.strip()
    df = df[df["text"] != ""].drop_duplicates(subset=["text"]).reset_index(drop=True)

    train, test = train_test_split(df, test_size=cfg["data"]["test_size"], random_state=cfg["seed"],
                                   stratify=df["category"])
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=out.parent, prefix=".tmp-"))
    train.to_csv(tmp / "train.csv", index=False)
    test.to_csv(tmp / "test.csv", index=False)
    atomic_write_json(tmp / "manifest.json", {
        "data_version": cfg["data"]["data_version"],
        "raw_path": cfg["data"]["raw_path"],
        "raw_sha256": sha256_file(raw),
        "rows_raw": n_raw, "rows_after_dedup": len(df), "rows_train": len(train), "rows_test": len(test),
        "test_size": cfg["data"]["test_size"], "seed": cfg["seed"],
        "train_sha256": sha256_file(tmp / "train.csv"), "test_sha256": sha256_file(tmp / "test.csv"),
        "class_counts_train": train["category"].value_counts().sort_index().to_dict(),
    })
    if out.exists():
        shutil.rmtree(out)
    tmp.rename(out)  # атомарная публикация каталога
    print(f"[prepare] {n_raw} -> {len(df)} rows; train={len(train)} test={len(test)} -> {out.relative_to(ROOT)}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    run(a.config, a.force)


if __name__ == "__main__":
    main()
