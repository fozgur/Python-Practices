from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def load_config(path: str | Path | None = None) -> dict:
    load_dotenv(ROOT / ".env")
    path = Path(path) if path else ROOT / os.environ.get("EDF_CONFIG", "config.yaml")
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    cfg["paths"]["data_dir"] = str(ROOT / cfg["paths"]["data_dir"])
    cfg["paths"]["db"] = str(ROOT / cfg["paths"]["db"])
    return cfg
