"""Fetch FEC 2026 candidate, committee, linkage and candidate-summary files.

Downloads the zips and header CSVs (no API key needed), names the columns, and
writes tidy Parquet to $WPFYR_RAW_DIR/fec/parquet/ plus 100-row CSV samples to
data/processed/samples/. Idempotent: downloads are cached by SHA-256 and a
Parquet file is rebuilt only if its source is newer or --force is given.
"""
from __future__ import annotations

import argparse
import logging
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wpfyr.fec_masters import TABLES, columns_for, parse_pipe, tidy  # noqa: E402
from wpfyr.paths import REPO_ROOT, raw_dir  # noqa: E402
from wpfyr.provenance import download, extract_zip_member  # noqa: E402

LICENSE = "Public domain (U.S. government work, FEC)"
CYCLE = "26"
BULK = f"https://www.fec.gov/files/bulk-downloads/20{CYCLE}"
HEADERS = "https://www.fec.gov/files/bulk-downloads/data_dictionaries"
SAMPLES = REPO_ROOT / "data" / "processed" / "samples"
SAMPLE_ROWS = 100

log = logging.getLogger("fec_masters")


def build(table: str, force: bool = False) -> tuple[Path, int]:
    meta = TABLES[table]
    header_text = None
    if meta["header"]:
        hp = download(f"{HEADERS}/{meta['header']}", f"fec/headers/{meta['header']}",
                      license=LICENSE, notes=f"Column names for {table}", force=force)
        header_text = hp.read_text()
    zip_name = f"{table}{CYCLE}.zip"
    zp = download(f"{BULK}/{zip_name}", f"fec/20{CYCLE}/{zip_name}", license=LICENSE,
                  notes=f"FEC bulk file {table}, 2025-2026 cycle", force=force)
    out = raw_dir() / "fec" / "parquet" / f"{table}.parquet"
    if out.exists() and not force and out.stat().st_mtime >= zp.stat().st_mtime:
        import polars as pl
        n = pl.scan_parquet(out).select(pl.len()).collect().item()
        log.info("%s: up to date, %d rows (%s)", table, n, out)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            txt = extract_zip_member(zp, _member(zp), tmp)
            df = tidy(table, parse_pipe(txt, columns_for(table, header_text)))
        out.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(out)
        n = df.height
        log.info("%s: wrote %d rows x %d cols -> %s", table, n, df.width, out)
    import polars as pl
    SAMPLES.mkdir(parents=True, exist_ok=True)
    pl.read_parquet(out).head(SAMPLE_ROWS).write_csv(SAMPLES / f"fec_{table}_sample.csv")
    return out, n


def _member(zp: Path) -> str:
    import zipfile
    with zipfile.ZipFile(zp) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".txt")]
    if len(names) != 1:
        raise ValueError(f"{zp}: expected one .txt member, found {names}")
    return names[0]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="re-download and rebuild")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for table in TABLES:
        build(table, args.force)


if __name__ == "__main__":
    main()
