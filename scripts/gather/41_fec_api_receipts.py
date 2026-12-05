"""Close the receipts coverage gap with the OpenFEC API (needs FEC_API_KEY in the environment).

Run after 40_fec_receipts.py. First, for every top-50 committee, read its filings list
(/committee/{id}/filings/, cycle 2026) and drop the bulk rows of filings an amendment
replaced; the bulk-only check runs on what is left. Then for every committee that misses
the 1% check:
  1. compare the API's /committee/{id}/totals/ (cycle 2026) with the bulk summary (never cached);
  2. pull raw e-filed Schedule A lines from /schedules/schedule_a/efile/ (min_date 2025-01-01),
     when the committee has at most --max-rows lines. Only the latest filing of each report,
     2025-2026 transactions, and filings whose coverage ends by the bulk summary's are kept;
     the filings an amendment replaced are dropped from the bulk rows too;
  3. merge with the bulk rows (see `merge_sources`) and re-run the coverage check.
New API rows go to $WPFYR_RAW_DIR/fec/parquet/receipts_api_efile_2026.parquet (origin =
api_efile), recorded in data/manifest.json with its checksum. Responses are cached per day
under $WPFYR_RAW_DIR/fec/api/ (--refresh bypasses the cache). The key is never logged or
stored. Writes the final data/processed/receipts_coverage_top50.csv, with the bulk-only
result alongside.

Usage: set -a; . <env file>; set +a; python scripts/gather/41_fec_api_receipts.py [--max-rows 25000] [--refresh]
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import polars as pl

from wpfyr.fec_api import FecApi, count_of, fetch_all
from wpfyr.fec_receipts import (
    coverage, merge_sources, normalise_efile, superseded_filings, top_spenders, within_summary_period,
    RECEIPT_FILES, amended_bulk_filings, normalise_filings, pull_decision, replaced_in_data,
)
from wpfyr.paths import REPO_ROOT, raw_dir
from wpfyr.provenance import record_file

PROCESSED = REPO_ROOT / "data" / "processed"
EFILE = "/schedules/schedule_a/efile"
MIN_DATE = "2025-01-01"
LICENSE = "Public domain (U.S. government work, FEC)"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-rows", type=int, default=25_000, help="skip efile pull above this many lines")
    ap.add_argument("--refresh", action="store_true", help="ignore cached API pages")
    args = ap.parse_args()
    api = FecApi()
    snapshot = date.today().isoformat()
    pq = raw_dir() / "fec" / "parquet"

    ie = pl.read_parquet(pq / "independent_expenditures_2026.parquet")
    bulk = pl.concat([pl.read_parquet(pq / "receipts_individual_2026.parquet"),
                      pl.read_parquet(pq / "receipts_committee_2026.parquet")], how="diagonal_relaxed")
    webk = pl.read_parquet(pq / "receipts_summary_2026.parquet")
    top = top_spenders(ie, 50)

    # Superseded filings for every top-50 committee, from its filings list (one or two calls
    # each), so amendments are not double-counted in bulk even where no lines are pulled.
    filing_rows, filing_notes = [], {}
    for cid in top["committee_id"]:
        rows, _, note = fetch_all(api, f"/committee/{cid}/filings", {"cycle": 2026, "per_page": 100},
                                  refresh=args.refresh)
        filing_rows.extend(rows)
        if note:
            filing_notes[cid] = f"filings list: {note}"
            print(f"WARNING {cid}: filings list {note}", file=sys.stderr, flush=True)
    filings = normalise_filings(filing_rows)
    sup_listed = superseded_filings(filings)
    in_bulk = bulk.select("committee_id", "filing_id").unique()
    sup_filings, kept = replaced_in_data(sup_listed, filings, in_bulk)
    st0: dict = {}
    bulk_clean = merge_sources(bulk, pl.DataFrame(), sup_filings, st0)
    print(f"superseded filings from filings lists: {sup_listed.height}; replacement in bulk, dropped: "
          f"{sup_filings.height} ({st0['bulk_superseded']} bulk rows); kept: {kept.height}")

    before = coverage(top, bulk_clean, webk)
    todo = before.filter(pl.col("status") == "fail")["committee_id"].to_list()

    info, all_rows = [], []
    for cid in before["committee_id"]:
        t = api.get(f"/committee/{cid}/totals", {"cycle": 2026}, use_cache=False).get("results") or [{}]
        row = {"committee_id": cid, "api_total_receipts": t[0].get("receipts"),
               "api_coverage_end": (t[0].get("coverage_end_date") or "")[:10] or None,
               "efile_lines": None, "efile_rows_fetched": 0, "efile_note": filing_notes.get(cid)}
        if cid in todo:
            q = {"committee_id": cid, "min_date": MIN_DATE, "per_page": 100}
            n = count_of(api.get(EFILE, {**q, "per_page": 1}, use_cache=False))
            row["efile_lines"] = n
            pull, note = pull_decision(n, args.max_rows)
            if pull:
                rows, _, note = fetch_all(api, EFILE, q, refresh=args.refresh)
                row["efile_rows_fetched"] = len(rows)
                if note:
                    print(f"WARNING {cid}: {note}", file=sys.stderr, flush=True)
                all_rows.extend(rows)
            row["efile_note"] = "; ".join(x for x in (row["efile_note"], note) if x) or None
        info.append(row)
        print(cid, row["efile_lines"], row["efile_rows_fetched"], row["efile_note"] or "", flush=True)

    efile_all = normalise_efile(all_rows, snapshot, latest_only=False, cycle_only=False)
    extra = normalise_efile(all_rows, snapshot)
    n_latest = extra.height
    extra = within_summary_period(extra, webk)
    present = pl.concat([in_bulk, extra.select("committee_id", "filing_id").unique()]).unique()
    sup_after, kept = replaced_in_data(sup_listed, filings, present)
    print(f"superseded originals kept because no replacement is in the data: {kept.height} "
          f"({bulk.join(kept, on=['committee_id', 'filing_id'], how='semi').height} bulk rows)")
    sup = pl.concat([sup_after, superseded_filings(efile_all)]).unique()
    amended = amended_bulk_filings(bulk_clean, extra)
    print(f"bulk filings replaced by a newer API amendment (not in its chain): {amended.height}")
    sup = pl.concat([sup, amended]).unique()
    stats: dict = {}
    merged = merge_sources(bulk, extra, sup, stats)
    api_rows = merged.filter(pl.col("origin") != "bulk")
    pulled = sum(1 for r in info if r["efile_rows_fetched"])
    print(f"efile rows fetched {efile_all.height}; latest filings, in cycle {n_latest}; "
          f"within the bulk summary period {extra.height}; new vs bulk {api_rows.height}; "
          f"superseded filings {sup.height}")
    print("rows dropped by rule:", stats)
    src = "https://api.open.fec.gov/v1/schedules/schedule_a/efile/?min_date=2025-01-01&committee_id=<per committee>"
    common = (f"OpenFEC /schedules/schedule_a/efile/ (raw e-filed lines), queried {snapshot}, for {pulled} of the "
              f"{len(todo)} top-50 committees that missed the 1% check on bulk data alone (the rest were skipped "
              f"for size or had no lines; see efile_note in receipts_coverage_top50.csv).")
    for rule, df in (("api_efile", api_rows), ("superseded", sup)):
        out_path = pq / RECEIPT_FILES[rule]
        df.write_parquet(out_path)
        record_file(out_path, src, license=LICENSE, notes=common + (
            " Rows: latest filing per report, 2025-2026, coverage ending by the bulk summary's, not already in "
            "bulk. Read with wpfyr.fec_receipts.load_receipts, not by concatenating the Parquet files."
            if rule == "api_efile" else
            " (committee_id, filing_id) of filings an amendment replaced, from every top-50 committee's "
            "/committee/{id}/filings/ list plus the e-filed lines; load_receipts drops their bulk rows."))
    after = coverage(top, merged, webk)

    out = (
        after.join(pl.DataFrame(info), on="committee_id")
        .join(before.select("committee_id", pl.col("pct_gap").alias("pct_gap_bulk_only"),
                            pl.col("status").alias("status_bulk_only")), on="committee_id")
        .join(api_rows.group_by("committee_id").agg(pl.len().alias("api_rows_used")), on="committee_id", how="left")
        .with_columns(pl.col("api_rows_used").fill_null(0),
                      snapshot_date_bulk=pl.lit(str(bulk["snapshot_date"].min())),
                      snapshot_date_api=pl.lit(snapshot))
    )
    out.write_csv(PROCESSED / "receipts_coverage_top50.csv")
    print("\nbefore:", dict(before["status"].value_counts().iter_rows()))
    print("after: ", dict(after["status"].value_counts().iter_rows()))
    print(f"bulk snapshot {bulk['snapshot_date'].min()}; API queried {snapshot}")
    t = out.filter(pl.col("reported_total_receipts").is_not_null())
    print(f"unexplained: ${t['unexplained'].sum():,.0f} of ${t['reported_total_receipts'].sum():,.0f}")


if __name__ == "__main__":
    main()
