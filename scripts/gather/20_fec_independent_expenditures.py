"""Gather 2026 FEC independent expenditures (Schedule E) and electioneering communications.

Uses FEC bulk files (no API key). Writes Parquet to $WPFYR_RAW_DIR/fec/parquet/,
logs raw (not deduped) totals by office, and writes the distinct spender committee
ids to data/processed/ie_spender_committees.csv (input to ticket #7).

Not covered by bulk files, so not fetched here: Schedule E filing form / report type /
memo code (columns exist but are null) and party coordinated expenditures (Schedule F).
Both need the API with FEC_API_KEY; see docs/data-sources.md.

Usage: python scripts/gather/20_fec_independent_expenditures.py [--force]
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import polars as pl

from wpfyr.fec_ie import normalise_ec, normalise_ie, spender_committees, totals_by_office
from wpfyr.paths import REPO_ROOT, raw_dir
from wpfyr.provenance import download

LICENSE = "Public domain (U.S. government work, FEC)"
BASE = "https://www.fec.gov/files/bulk-downloads/2026/"
IE_FILE = "independent_expenditure_2026.csv"
EC_FILE = "ElectioneeringComm_2026.csv"
PROCESSED = REPO_ROOT / "data" / "processed"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download even if cached")
    args = ap.parse_args()

    snapshot = date.today().isoformat()
    ie_raw = download(
        BASE + IE_FILE, f"fec/ie/{IE_FILE}", license=LICENSE, force=args.force,
        notes="Schedule E independent expenditures, 2026 cycle, bulk file. Raw, includes 24/48-hour reports and amendments.",
    )
    ec_raw = download(
        BASE + EC_FILE, f"fec/ie/{EC_FILE}", license=LICENSE, force=args.force,
        notes="Electioneering communications, 2026 cycle, bulk file.",
    )

    ie = normalise_ie(ie_raw, snapshot)
    ec = normalise_ec(ec_raw, snapshot)
    out = raw_dir() / "fec" / "parquet"
    out.mkdir(parents=True, exist_ok=True)
    ie.write_parquet(out / "independent_expenditures_2026.parquet")
    ec.write_parquet(out / "electioneering_2026.parquet")

    PROCESSED.mkdir(parents=True, exist_ok=True)
    print(f"Snapshot date: {snapshot} (post-general reports due 2026-12-03; refresh after)")
    for label, df in (("Schedule E independent expenditures", ie), ("Electioneering communications", ec)):
        t = totals_by_office(df)
        print(f"\n{label}: {df.height} raw rows, ${df['amount'].sum():,.2f}, {df['amount'].null_count()} unparsed amounts")
        pl.Config.set_tbl_cols(10)
        pl.Config.set_float_precision(2)
        pl.Config.set_fmt_float("full")
        print(t)
    t_ie = totals_by_office(ie).with_columns(source=pl.lit("schedule_e"))
    t_ec = totals_by_office(ec).with_columns(source=pl.lit("electioneering"))
    t_ie.vstack(t_ec).with_columns(snapshot_date=pl.lit(snapshot)).write_csv(
        PROCESSED / "ie_raw_totals_by_office.csv"
    )

    spenders = spender_committees(ie)
    spenders.select("committee_id", "committee_name", "rows", "total_amount").write_csv(
        PROCESSED / "ie_spender_committees.csv"
    )
    n_ec_only = spender_committees(ec)["committee_id"].n_unique()
    print(f"\nDistinct Schedule E spender committees: {spenders.height}")
    print(f"Distinct electioneering spender committees: {n_ec_only} (not in the committee csv)")


if __name__ == "__main__":
    main()
