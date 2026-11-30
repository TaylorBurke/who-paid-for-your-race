"""Normalise FEC independent expenditure (Schedule E) and electioneering bulk files.

Pure functions, no network. Raw (not deduped) rows are kept: 24/48-hour reports
duplicate later periodic reports, so Epic 2 dedupes using `file_num`,
`amendment_ind`, `prev_file_num` and `transaction_id`.
"""
from __future__ import annotations

from pathlib import Path

import polars as pl

IE_RENAME = {
    "cand_id": "candidate_id",
    "cand_name": "candidate_name",
    "spe_id": "committee_id",
    "spe_nam": "committee_name",
    "ele_type": "election_type",
    "can_office_state": "candidate_office_state",
    "can_office_dis": "candidate_office_district",
    "can_office": "candidate_office",
    "cand_pty_aff": "candidate_party",
    "exp_amo": "amount",
    "exp_date": "expenditure_date",
    "agg_amo": "aggregate_amount",
    "sup_opp": "support_oppose",
    "pur": "purpose",
    "pay": "payee",
    "file_num": "filing_id",
    "amndt_ind": "amendment_ind",
    "tran_id": "transaction_id",
    "image_num": "image_num",
    "receipt_dat": "receipt_date",
    "fec_election_yr": "fec_election_year",
    "prev_file_num": "prev_filing_id",
    "dissem_dt": "dissemination_date",
}
# Not in the bulk file; only the API (/schedules/schedule_e/) has them.
IE_API_ONLY = ["filing_form", "report_type", "memo_code"]
IE_DATES = ["expenditure_date", "receipt_date", "dissemination_date"]

EC_RENAME = {
    "CANDIDATE_ID": "candidate_id",
    "CANDIDATE_NAME": "candidate_name",
    "CANDIDATE_OFFICE": "candidate_office",
    "CANDIDATE_STATE": "candidate_office_state",
    "CANDIDATE_DISTRICT": "candidate_office_district",
    "COMMITTEE_ID": "committee_id",
    "COMMITTEE_NAME": "committee_name",
    "SB_IMAGE_NUM": "image_num",
    "PAYEE_NAME": "payee",
    "PAYEE_STREET": "payee_street",
    "PAYEE_CITY": "payee_city",
    "PAYEE_STATE": "payee_state",
    "DISBURSEMENT_DESCRIPTION": "purpose",
    "DISBURSEMENT_DATE": "disbursement_date",
    "COMMUNICATION_DATE": "communication_date",
    "PUBLIC_DISBURSEMENT_DATE": "public_disbursement_date",
    "REPORTED_DISBURSEMENT_AMOUNT": "reported_amount",
    "NUMBER_OF_CANDIDATES": "number_of_candidates",
    "CALCULATED_CANDIDATE_SHARE": "candidate_share",
}
EC_DATES = ["disbursement_date", "communication_date", "public_disbursement_date"]


def _read(path: Path) -> pl.DataFrame:
    # All strings first: FEC files have blanks and odd values; cast explicitly.
    return pl.read_csv(
        path, infer_schema=False, encoding="utf8-lossy", truncate_ragged_lines=True
    )


def _money(col: str) -> pl.Expr:
    return (
        pl.col(col).str.replace_all(r"[,$\s]", "").str.replace(r"^\((.*)\)$", "-$1")
        .cast(pl.Float64, strict=False)
    )


def _date(col: str) -> pl.Expr:
    return pl.col(col).str.strip_chars().str.to_date("%d-%b-%y", strict=False)


def _blank_to_null(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(
        pl.col(c).str.strip_chars().replace("", None) for c in df.columns if df[c].dtype == pl.String
    )


def normalise_ie(path: Path, snapshot_date: str) -> pl.DataFrame:
    df = _read(path)
    missing = set(IE_RENAME) - set(df.columns)
    if missing:
        raise ValueError(f"{path} is missing expected columns: {sorted(missing)}")
    df = _blank_to_null(df.select(list(IE_RENAME)).rename(IE_RENAME))
    df = df.with_columns(
        _money("amount"), _money("aggregate_amount"), *[_date(c) for c in IE_DATES]
    ).with_columns(
        pl.col("filing_id").cast(pl.Int64, strict=False),
        pl.col("prev_filing_id").cast(pl.Int64, strict=False),
        pl.col("fec_election_year").cast(pl.Int32, strict=False),
        *[pl.lit(None, dtype=pl.String).alias(c) for c in IE_API_ONLY],
        pl.lit(snapshot_date).str.to_date().alias("snapshot_date"),
    )
    return df


def normalise_ec(path: Path, snapshot_date: str) -> pl.DataFrame:
    df = _read(path)
    missing = set(EC_RENAME) - set(df.columns)
    if missing:
        raise ValueError(f"{path} is missing expected columns: {sorted(missing)}")
    df = _blank_to_null(df.select(list(EC_RENAME)).rename(EC_RENAME))
    # `reported_amount` is the full cost of the communication, repeated on every
    # candidate row it names. `amount` is the per-candidate share, so summing it
    # does not double count multi-candidate communications.
    df = df.with_columns(_money("reported_amount"), _money("candidate_share"))
    return df.with_columns(
        pl.col("candidate_share").alias("amount"), *[_date(c) for c in EC_DATES],
        pl.col("number_of_candidates").cast(pl.Int32, strict=False),
        pl.lit(snapshot_date).str.to_date().alias("snapshot_date"),
    )


# Obvious bad filings exist (e.g. $9,000,000,000 "expenditures" by spoof filers).
# We keep them in the raw data and only report them separately; Epic 2 decides.
OUTLIER_AMOUNT = 100_000_000


def totals_by_office(df: pl.DataFrame) -> pl.DataFrame:
    """Raw (not deduped) rows and dollars by candidate office (H/S/P).

    `total_amount` is everything. `total_excl_outliers` leaves out rows with
    |amount| >= OUTLIER_AMOUNT (informational only).
    """
    big = pl.col("amount").abs() >= OUTLIER_AMOUNT
    return (
        df.group_by("candidate_office")
        .agg(
            pl.len().alias("rows"),
            pl.col("amount").sum().alias("total_amount"),
            big.sum().alias("rows_outlier"),
            pl.col("amount").filter(~big).sum().alias("total_excl_outliers"),
        )
        .sort("candidate_office", nulls_last=True)
    )


def spender_committees(*frames: pl.DataFrame) -> pl.DataFrame:
    """Distinct spender committee ids across frames, with the most common name."""
    cols = ["committee_id", "committee_name", "amount"]
    all_rows = pl.concat([f.select(cols) for f in frames]).filter(pl.col("committee_id").is_not_null())
    names = (
        all_rows.group_by("committee_id", "committee_name").agg(pl.len().alias("n"))
        .sort(["n", "committee_name"], descending=[True, False])
        .group_by("committee_id", maintain_order=True).first()
        .select("committee_id", "committee_name")
    )
    agg = all_rows.group_by("committee_id").agg(
        pl.len().alias("rows"), pl.col("amount").sum().alias("total_amount")
    )
    return agg.join(names, on="committee_id").select(
        "committee_id", "committee_name", "rows", "total_amount"
    ).sort("committee_id")
