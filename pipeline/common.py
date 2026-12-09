"""Общие утилиты pipeline: конфиги, хеши, git/окружение, атомарная запись, MLflow."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = os.getenv("MLFLOW_EXPERIMENT", "txn-categorizer")
REGISTERED_MODEL = os.getenv("REGISTERED_MODEL", "txn-categorizer")
RELEASES_DIR = ROOT / "models" / "releases"


def load_config(path: str | Path) -> dict:
    path = ROOT / path if not Path(path).is_absolute() else Path(path)
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    cfg["_config_path"] = str(path.relative_to(ROOT))
    cfg["_config_sha"] = sha256_bytes(path.read_bytes())
    return cfg


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def processed_dir(cfg: dict) -> Path:
    d = cfg["data"]
    key = sha256_bytes(json.dumps(
        {"raw": sha256_file(ROOT / d["raw_path"]), "test_size": d["test_size"], "seed": cfg["seed"]},
        sort_keys=True).encode())[:10]
    return ROOT / "data" / "processed" / f"{d['data_version']}-{key}"


def pipeline_key(cfg: dict) -> str:
    """Ключ запуска: одинаковые входы (конфиг, данные, eval) → тот же каталог результатов."""
    payload = {
        "config_sha": cfg["_config_sha"],
        "data_sha": sha256_file(ROOT / cfg["data"]["raw_path"]),
        "eval_sha": sha256_file(ROOT / cfg["eval"]["path"]),
    }
    return sha256_bytes(json.dumps(payload, sort_keys=True).encode())[:10]


def run_dir(cfg: dict) -> Path:
    return ROOT / "artifacts" / "pipeline_runs" / cfg["name"] / pipeline_key(cfg)


def git_info() -> dict:
    def _git(*args: str) -> str:
        try:
            return subprocess.check_output(["git", *args], cwd=ROOT, stderr=subprocess.DEVNULL, text=True).strip()
        except Exception:
            return ""
    commit = _git("rev-parse", "HEAD") or os.getenv("GIT_COMMIT", "unknown")
    # изменения в каталогах с результатами не делают код «грязным»
    status = _git("status", "--porcelain", "--", ".", ":!artifacts", ":!models/releases", ":!data/processed", ":!logs")
    return {"git_commit": commit, "git_dirty": bool(status), "git_tag": _git("describe", "--tags", "--always")}


def env_info() -> dict:
    libs = {}
    for lib in ["scikit-learn", "numpy", "pandas", "mlflow", "joblib", "fastapi"]:
        try:
            libs[lib] = metadata.version(lib)
        except metadata.PackageNotFoundError:
            libs[lib] = "n/a"
    return {"python": platform.python_version(), "platform": platform.platform(), **libs}


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, 0o644)  # mkstemp создаёт 0600 — сервис под другим пользователем не прочитал бы файл
    os.replace(tmp, path)


def atomic_write_json(path: Path, obj: dict) -> None:
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2, default=str) + "\n")


def atomic_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dst.parent, prefix=f".{dst.name}.")
    os.close(fd)
    shutil.copyfile(src, tmp)
    os.chmod(tmp, 0o644)
    os.replace(tmp, dst)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def setup_mlflow():
    import mlflow
    uri = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{ROOT / 'mlflow.db'}")
    mlflow.set_tracking_uri(uri)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=(ROOT / "mlruns").as_uri())
    mlflow.set_experiment(EXPERIMENT)
    return mlflow


def flatten(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        if k.startswith("_"):
            continue
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, key + "."))
        else:
            out[key] = v
    return out


def command_line() -> str:
    """Команда запуска шага в виде `python -m pipeline.<step> --config ...` (без абсолютных путей)."""
    if not sys.argv:
        return ""
    try:
        module = ".".join(Path(sys.argv[0]).resolve().relative_to(ROOT).with_suffix("").parts)
    except ValueError:
        module = Path(sys.argv[0]).name
    return " ".join(["python", "-m", module, *sys.argv[1:]])
