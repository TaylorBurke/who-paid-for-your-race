"""Repo and raw-data locations. Raw dir comes from WPFYR_RAW_DIR."""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = REPO_ROOT / "data" / "manifest.json"
RAW_DIR_ENV = "WPFYR_RAW_DIR"


def raw_dir() -> Path:
    """Raw data directory: $WPFYR_RAW_DIR if set and non-empty, else <repo>/data/raw."""
    value = os.environ.get(RAW_DIR_ENV, "").strip()
    return Path(value).expanduser() if value else REPO_ROOT / "data" / "raw"
