"""Close the receipts coverage gap with the OpenFEC API (needs FEC_API_KEY in the environment).

For every top-50 committee that missed the 1% check in 40_fec_receipts.py:
  1. compare the API's /committee/{id}/totals/ (cycle 2026) with the bulk summary;
  2. pull raw e-filed Schedule A lines from /schedules/schedule_a/efile/ (filings the bulk
     itemized files may not carry yet), when the committee has at most --max-rows lines;
  3. merge with the bulk rows (one row per committee + transaction id, newest filing wins,
     bulk wins a tie) and re-run the coverage check.
New API rows go to $WPFYR_RAW_DIR/fec/parquet/receipts_api_efile_2026.parquet with
origin = api_efile. Responses are cached under $WPFYR_RAW_DIR/fec/api/. The key is never
logged or stored. Rewrites data/processed/receipts_coverage_top50.csv with before/after columns.

Usage: set -a; . <env file>; set +a; python scripts/gather/41_fec_api_receipts.py [--max-rows 2500]
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import polars as pl

from wpfyr.fec_api import FecApi
from wpfyr.fec_receipts import coverage, merge_sources, normalise_efile, parse_webk, top_spenders
from wpfyr.paths import REPO_ROOT, raw_dir

PROCESSED = REPO_ROOT / "data" / "processed"
EFILE = "/schedules/schedule_a/efile"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-rows", type=int, default=2500, help="skip efile pull above this many lines")
    args = ap.parse_args()
    api = FecApi()
    snapshot = date.today().isoformat()
    pq = raw_dir() / "fec" / "parquet"

    ie = pl.read_parquet(pq / "independent_expenditures_2026.parquet")
    bulk = pl.concat([pl.read_parquet(pq / "receipts_individual_2026.parquet"),
                      pl.read_parquet(pq / "receipts_committee_2026.parquet")], how="diagonal_relaxed")
    webk = pl.read_parquet(pq / "receipts_summary_2026.parquet")
    top = top_spenders(ie, 50)
    before = coverage(top, bulk, webk)
    todo = before.filter(pl.col("status") == "fail")["committee_id"].to_list()

    info, frames = [], []
    for cid in before["committee_id"]:
        t = api.get(f"/committee/{cid}/totals", {"cycle": 2026}).get("results") or [{}]
        row = {"committee_id": cid, "api_total_receipts": t[0].get("receipts"),
               "api_coverage_end": (t[0].get("coverage_end_date") or "")[:10] or None,
               "efile_lines": None, "efile_rows_fetched": 0, "efile_note": None}
        if cid in todo:
            n = api.get(EFILE, {"committee_id": cid, "per_page": 1})["pagination"]["count"]
            row["efile_lines"] = n
            if n > args.max_rows:
                row["efile_note"] = f"skipped: {n} efile lines (> {args.max_rows})"
            else:
                rows = [r for page in api.pages(EFILE, {"committee_id": cid, "per_page": 100}) for r in page]
                row["efile_rows_fetched"] = len(rows)
                if rows:
                    frames.append(normalise_efile(rows, snapshot))
        info.append(row)
        print(cid, row["efile_lines"], row["efile_rows_fetched"], row["efile_note"] or "", flush=True)

    extra = pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()
    merged = merge_sources(bulk, extra)
    if extra.width:
        new_keys = merged.filter(pl.col("origin") != "bulk")
        new_keys.write_parquet(pq / "receipts_api_efile_2026.parquet")
    after = coverage(top, merged, webk)

    out = (
        after.join(pl.DataFrame(info), on="committee_id")
        .join(before.select("committee_id", pl.col("pct_gap").alias("pct_gap_bulk_only"),
                            pl.col("status").alias("status_bulk_only")), on="committee_id")
        .join(merged.filter(pl.col("origin") != "bulk").group_by("committee_id").agg(
            pl.len().alias("api_rows_used")), on="committee_id", how="left")
        .with_columns(pl.col("api_rows_used").fill_null(0), snapshot_date=pl.lit(snapshot))
    )
    out.write_csv(PROCESSED / "receipts_coverage_top50.csv")
    print("\nbefore:", dict(before["status"].value_counts().iter_rows()))
    print("after: ", dict(after["status"].value_counts().iter_rows()))


if __name__ == "__main__":
    main()
