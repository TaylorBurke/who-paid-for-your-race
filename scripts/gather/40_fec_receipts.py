"""Gather itemized receipts (Schedule A) for every committee that made independent expenditures.

Uses FEC bulk files (no API key): `indiv26.zip` (individual contributions, ~2.7 GB zipped),
`oth26.zip` (committee-to-committee transactions) and `webk26.zip` (PAC and party summary).
Zips are streamed and filtered to the spender committee ids in
data/processed/ie_spender_committees.csv; nothing large is extracted.

Writes Parquet to $WPFYR_RAW_DIR/fec/parquet/:
  receipts_individual_2026.parquet, receipts_committee_2026.parquet, receipts_summary_2026.parquet
and data/processed/receipts_coverage_top50_bulk_only.csv. Run 41_fec_api_receipts.py next: it
closes the gap with the API and writes the final data/processed/receipts_coverage_top50.csv.

PRIVACY: rows contain individual donors' names and addresses. Federal law (52 U.S.C.
30111(a)(4)) bars using them to solicit contributions or for commercial purposes. Keep
them in the raw dir; never publish them as a list.

Usage: python scripts/gather/40_fec_receipts.py [--force]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import polars as pl

from wpfyr.fec_receipts import (
    coverage, normalise_receipts, receipts_only, parse_webk, stream_filter, top_spenders,
)
from wpfyr.paths import REPO_ROOT, raw_dir
from wpfyr.provenance import download, load_manifest, open_zip_member

LICENSE = "Public domain (U.S. government work, FEC)"
BASE = "https://www.fec.gov/files/bulk-downloads/2026/"
PROCESSED = REPO_ROOT / "data" / "processed"
NOTES = {
    "indiv": "FEC bulk individual contributions (Schedule A itemized), 2025-2026 cycle; member itcont.txt",
    "oth": "FEC bulk committee-to-committee transactions, 2025-2026 cycle; member itoth.txt",
    "webk": "FEC bulk PAC and party summary (total receipts, coverage end date), 2025-2026 cycle",
}
MEMBER = {"indiv": "itcont.txt", "oth": "itoth.txt"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download and rebuild")
    args = ap.parse_args()
    out = raw_dir() / "fec" / "parquet"
    out.mkdir(parents=True, exist_ok=True)

    ids = pl.read_csv(PROCESSED / "ie_spender_committees.csv")["committee_id"].to_list()

    zips = {
        name: download(BASE + f"{name}26.zip", f"fec/2026/{name}26.zip", license=LICENSE,
                       force=args.force, notes=NOTES[name])
        for name in ("indiv", "oth", "webk")
    }
    # The snapshot is when the bulk files were downloaded (a cached download keeps its date),
    # not today: the earliest retrieval of the three, from the manifest.
    files = load_manifest()["files"]
    snapshot = min(files[f"fec/2026/{n}26.zip"]["retrieved_at"] for n in zips)[:10]
    print(f"Spender committees: {len(ids)}; bulk snapshot {snapshot}")

    with open_zip_member(zips["webk"]) as fh:
        webk = parse_webk(fh.read())
    webk.write_parquet(out / "receipts_summary_2026.parquet")

    frames = {}
    for name, source in (("indiv", "indiv"), ("oth", "oth")):
        with open_zip_member(zips[name], MEMBER[name]) as fh:
            raw = stream_filter(fh, ids)
        n_all = raw.height
        raw = receipts_only(raw)
        print(f"{source}: {n_all} rows for spender committees, {raw.height} are receipts or refunds")
        df = normalise_receipts(raw, source, snapshot)
        path = out / ("receipts_individual_2026.parquet" if source == "indiv" else "receipts_committee_2026.parquet")
        df.write_parquet(path)
        frames[source] = df
        n_c = df["committee_id"].n_unique()
        print(f"{source}: {df.height} rows, {n_c} committees, ${df['amount'].sum():,.0f} -> {path}")

    ie = pl.read_parquet(out / "independent_expenditures_2026.parquet")
    top = top_spenders(ie, 50)
    cov = coverage(top, pl.concat([frames["indiv"], frames["oth"]]), webk).with_columns(
        snapshot_date=pl.lit(snapshot)
    )
    cov.write_csv(PROCESSED / "receipts_coverage_top50_bulk_only.csv")
    print(cov.group_by("status").len())


if __name__ == "__main__":
    main()
