"""Cached downloads with a provenance manifest.

`download()` streams a URL into the raw dir and records url, retrieval time,
size, SHA-256 and license in data/manifest.json. Manifest paths are relative
to the raw dir, so the manifest is portable between machines.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Iterator
import urllib.request

from .paths import MANIFEST_PATH, raw_dir

USER_AGENT = "who-paid-for-your-race-data-pipeline/0.1 (+https://github.com/TaylorBurke/who-paid-for-your-race)"
CHUNK = 1024 * 1024


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(manifest_path: Path | None = None) -> dict:
    path = Path(manifest_path) if manifest_path else MANIFEST_PATH
    if not path.exists():
        return {"files": {}}
    with open(path) as f:
        data = json.load(f)
    data.setdefault("files", {})
    return data


def _save_manifest(manifest: dict, manifest_path: Path | None) -> None:
    path = Path(manifest_path) if manifest_path else MANIFEST_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    manifest["files"] = dict(sorted(manifest["files"].items()))
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(manifest, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _rel_key(dest: str | Path, base: Path) -> str:
    root = base.resolve()
    p = Path(dest)
    full = (p if p.is_absolute() else root / p).resolve()
    try:
        rel = full.relative_to(root)
    except ValueError:
        raise ValueError(f"dest {dest!r} escapes the raw dir") from None
    if not rel.parts:
        raise ValueError(f"dest {dest!r} is the raw dir itself")
    return rel.as_posix()


def download(
    url: str,
    dest: str | Path,
    *,
    license: str,
    notes: str | None = None,
    force: bool = False,
    manifest_path: Path | None = None,
) -> Path:
    """Download `url` to `dest` (relative to the raw dir) and record provenance.

    Skips the download when the file exists and its SHA-256 matches the
    manifest entry for the same URL. Streams to a temp file, so multi-GB
    files never sit in memory. Returns the absolute path.
    """
    if not license:
        raise ValueError("license/terms is required for every third-party source")
    base = raw_dir()
    key = _rel_key(dest, base)
    target = base / key
    manifest = load_manifest(manifest_path)
    entry = manifest["files"].get(key)

    if (
        not force
        and entry
        and entry.get("url") == url
        and target.exists()
        and sha256_file(target) == entry.get("sha256")
    ):
        return target

    target.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    h = hashlib.sha256()
    size = 0
    fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as out, urllib.request.urlopen(req, timeout=60) as resp:
            while chunk := resp.read(CHUNK):
                out.write(chunk)
                h.update(chunk)
                size += len(chunk)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

    manifest["files"][key] = {
        "url": url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bytes": size,
        "sha256": h.hexdigest(),
        "license": license,
        "notes": notes,
    }
    _save_manifest(manifest, manifest_path)
    return target


def record_file(
    path: str | Path, url: str, *, license: str, notes: str | None = None,
    manifest_path: Path | None = None,
) -> None:
    """Record a file we built from a live API (not downloadable as one file) in the manifest.

    `path` is under the raw dir. `url` must not carry credentials. Size, SHA-256 and the
    retrieval time are taken now.
    """
    if not license:
        raise ValueError("license/terms is required for every third-party source")
    if re.search(r"api_key=", url, re.I):
        raise ValueError("url must not contain an api_key")
    base = raw_dir()
    key = _rel_key(path, base)
    target = base / key
    manifest = load_manifest(manifest_path)
    manifest["files"][key] = {
        "url": url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bytes": target.stat().st_size,
        "sha256": sha256_file(target),
        "license": license,
        "notes": notes,
    }
    _save_manifest(manifest, manifest_path)


@contextmanager
def open_zip_member(zip_path: str | Path, member: str | None = None) -> Iterator[IO[bytes]]:
    """Stream one member out of a zip without extracting it.

    With `member=None` the zip must contain exactly one file.
    """
    with zipfile.ZipFile(zip_path) as zf:
        if member is None:
            names = [n for n in zf.namelist() if not n.endswith("/")]
            if len(names) != 1:
                raise ValueError(f"{zip_path} has {len(names)} members; name one: {names[:10]}")
            member = names[0]
        with zf.open(member) as f:
            yield f


def extract_zip_member(zip_path: str | Path, member: str, out_dir: str | Path) -> Path:
    """Extract just one member (streamed, safe against path traversal) into out_dir."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / Path(member).name
    with open_zip_member(zip_path, member) as src, open(out, "wb") as dst:
        while chunk := src.read(CHUNK):
            dst.write(chunk)
    return out


def record(
    url: str,
    dest: str | Path,
    *,
    license: str,
    notes: str | None = None,
    manifest_path: Path | None = None,
) -> Path:
    """Record provenance for a file that something other than `download()` wrote.

    Used for API responses fetched with a key: the caller passes the URL with
    the key already removed, and this refuses a URL that still carries one.
    """
    if not license:
        raise ValueError("license/terms is required for every third-party source")
    if "api_key=" in url.lower():
        raise ValueError("refusing to record a URL that contains an api_key")
    base = raw_dir()
    key = _rel_key(dest, base)
    target = base / key
    manifest = load_manifest(manifest_path)
    manifest["files"][key] = {
        "url": url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bytes": target.stat().st_size,
        "sha256": sha256_file(target),
        "license": license,
        "notes": notes,
    }
    _save_manifest(manifest, manifest_path)
    return target
