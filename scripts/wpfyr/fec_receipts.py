"""Itemized receipts (Schedule A) from FEC bulk `indiv` and `oth` files, plus the
committee summary (`webk`) used to check coverage.

Pure functions, no network. Both bulk files are huge (indiv is ~10 GB unzipped), so
`stream_filter` reads a byte stream line by line and keeps only lines whose first
field (CMTE_ID, the *filing* committee) is in the wanted set, before any parsing.

Raw rows are kept as filed: amendments and memo entries are not removed. Epic 2
dedupes. Individual names are personal data; see the legal note in
docs/data-sources.md (52 U.S.C. 30111(a)(4)).
"""
from __future__ import annotations

import io
from datetime import date
from typing import IO, Iterable

import polars as pl

# indiv and oth share one layout (FEC data_dictionaries/indiv_header_file.csv and
# oth_header_file.csv are identical).
ITEMIZED_COLUMNS = [
    "CMTE_ID", "AMNDT_IND", "RPT_TP", "TRANSACTION_PGI", "IMAGE_NUM", "TRANSACTION_TP",
    "ENTITY_TP", "NAME", "CITY", "STATE", "ZIP_CODE", "EMPLOYER", "OCCUPATION",
    "TRANSACTION_DT", "TRANSACTION_AMT", "OTHER_ID", "TRAN_ID", "FILE_NUM", "MEMO_CD",
    "MEMO_TEXT", "SUB_ID",
]
RENAME = {
    "CMTE_ID": "committee_id", "AMNDT_IND": "amendment_ind", "RPT_TP": "report_type",
    "TRANSACTION_PGI": "election_pgi", "IMAGE_NUM": "image_num",
    "TRANSACTION_TP": "transaction_type", "ENTITY_TP": "entity_type", "NAME": "name",
    "CITY": "city", "STATE": "state", "ZIP_CODE": "zip", "EMPLOYER": "employer",
    "OCCUPATION": "occupation", "TRANSACTION_DT": "transaction_date_raw",
    "TRANSACTION_AMT": "amount", "OTHER_ID": "other_id", "TRAN_ID": "transaction_id",
    "FILE_NUM": "filing_id", "MEMO_CD": "memo_code", "MEMO_TEXT": "memo_text",
    "SUB_ID": "sub_id",
}

# The FEC publishes no header file for the PAC/party summary (webk). Layout pinned
# from the FEC "Summary financial information, PACs and parties" description and
# checked against the data (27 fields; a different width raises).
WEBK_COLUMNS = [
    "CMTE_ID", "CMTE_NM", "CMTE_TP", "CMTE_DSGN", "CMTE_FILING_FREQ", "TTL_RECEIPTS",
    "TRANS_FROM_AFF", "INDV_CONTRIB", "OTHER_POL_CMTE_CONTRIB", "CAND_CONTRIB",
    "CAND_LOANS", "TTL_LOANS_RECEIVED", "TTL_DISB", "TRANF_TO_AFF", "INDV_REFUNDS",
    "OTHER_POL_CMTE_REFUNDS", "CAND_LOAN_REPAY", "LOAN_REPAY", "COH_BOP", "COH_COP",
    "DEBTS_OWED_BY", "NONFED_TRANS_RECEIVED", "CONTRIB_TO_OTHER_CMTE", "IND_EXP",
    "PTY_COORD_EXP", "NONFED_SHARE_EXP", "CVG_END_DT",
]
WEBK_TEXT = ["CMTE_ID", "CMTE_NM", "CMTE_TP", "CMTE_DSGN", "CMTE_FILING_FREQ", "CVG_END_DT"]

CYCLE_START, CYCLE_END = date(2025, 1, 1), date(2026, 12, 31)
# Transaction types on an `indiv` or `oth` row that are money *in* to the filing committee:
# the 10-19 series (contributions, transfers, loans, offsets, other receipts) and
# the party-account types 30-32. 20-29 are disbursements (e.g. 24K contribution made),
# which belong to the other committee's receipts, not this one's.
OTH_RECEIPT_PREFIXES = ("1", "30", "31", "32")
# entity_type values for donors that are committees (CAN candidate, CCM candidate committee,
# COM committee, PAC, PTY party); IND and ORG are "persons".
COMMITTEE_ENTITIES = ("CAN", "CCM", "COM", "PAC", "PTY")
REFUND_TYPES = ("20Y", "21Y", "22Y", "22Z", "22G", "22H", "22J", "22K", "22L", "22R", "22X")


def stream_filter(
    fh: IO[bytes], committee_ids: Iterable[str], columns: list[str] = ITEMIZED_COLUMNS,
    batch_lines: int = 500_000,
) -> pl.DataFrame:
    """Parse only the pipe-delimited lines whose first field is in `committee_ids`.

    Fixed-width check: a matching line with a different field count raises (an
    upstream layout change must not shift columns silently).
    """
    wanted = {c.encode() for c in committee_ids}
    frames: list[pl.DataFrame] = []
    buf: list[bytes] = []

    def flush() -> None:
        if buf:
            frames.append(_parse(b"".join(buf), columns))
            buf.clear()

    for line in io.BufferedReader(fh, 1 << 20):  # type: ignore[arg-type]
        if line[: line.find(b"|")] in wanted:
            buf.append(line if line.endswith(b"\n") else line + b"\n")
            if len(buf) >= batch_lines:
                flush()
    flush()
    if not frames:
        return pl.DataFrame(schema={c: pl.String for c in columns})
    return pl.concat(frames)


def _parse(data: bytes, columns: list[str]) -> pl.DataFrame:
    try:
        df = pl.read_csv(
            io.BytesIO(data), separator="|", has_header=False, quote_char=None,
            infer_schema=False, encoding="utf8-lossy", truncate_ragged_lines=False,
            new_columns=columns,
        )
    except (pl.exceptions.ComputeError, pl.exceptions.SchemaError) as e:
        raise ValueError(f"layout mismatch ({len(columns)} columns expected): {e}") from e
    if df.width != len(columns):
        raise ValueError(f"expected {len(columns)} columns, found {df.width}")
    return df.with_columns(pl.all().str.strip_chars().replace("", None))


def normalise_receipts(raw: pl.DataFrame, source: str, snapshot_date: str) -> pl.DataFrame:
    """Rename, type and flag raw itemized rows. `source` is 'indiv' or 'oth'.

    `is_memo` marks memo_code 'X' rows: informational detail already counted in
    another line, so sums must exclude them. `is_refund` marks refund types.
    `in_cycle` is True when the transaction date is in 2025-2026 (the files are
    keyed by report, so some rows carry older or garbled dates; they are kept).
    """
    if source not in ("indiv", "oth"):
        raise ValueError("source must be 'indiv' or 'oth'")
    missing = set(ITEMIZED_COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(f"missing columns: {sorted(missing)}")
    df = raw.select(ITEMIZED_COLUMNS).rename(RENAME)
    date_ = pl.col("transaction_date_raw").str.to_date("%m%d%Y", strict=False)
    return df.with_columns(
        pl.col("amount").cast(pl.Float64, strict=False),
        pl.col("filing_id").cast(pl.Int64, strict=False),
        pl.col("sub_id").cast(pl.Int64, strict=False),
        date_.alias("transaction_date"),
    ).with_columns(
        (pl.col("memo_code") == "X").fill_null(False).alias("is_memo"),
        pl.col("transaction_type").is_in(REFUND_TYPES).fill_null(False).alias("is_refund"),
        pl.col("transaction_date").is_between(CYCLE_START, CYCLE_END).fill_null(False).alias("in_cycle"),
        pl.lit(source).alias("source"),
        pl.lit(snapshot_date).str.to_date().alias("snapshot_date"),
    )


def normalise_efile(rows: list[dict], snapshot_date: str) -> pl.DataFrame:
    """OpenFEC /schedules/schedule_a/efile/ results -> the same columns as `normalise_receipts`.

    Efile rows have no sub_id and no bulk-style transaction type (`line_number` is kept
    instead, in the `line_number` column); they come from raw e-filings, ahead of FEC processing.
    """
    def g(r, k):
        v = r.get(k)
        return None if v in ("", None) else v

    recs = [
        {
            "committee_id": g(r, "committee_id"), "amendment_ind": g(r, "amendment_indicator"),
            "report_type": g(r, "report_type"), "election_pgi": None, "image_num": g(r, "image_number"),
            "transaction_type": None, "line_number": g(r, "line_number"),
            "entity_type": g(r, "entity_type"), "name": g(r, "contributor_name"),
            "city": g(r, "contributor_city"), "state": g(r, "contributor_state"),
            "zip": g(r, "contributor_zip"), "employer": g(r, "contributor_employer"),
            "occupation": g(r, "contributor_occupation"),
            "transaction_date_raw": g(r, "contribution_receipt_date"),
            "amount": g(r, "contribution_receipt_amount"), "other_id": None,
            "transaction_id": g(r, "transaction_id"), "filing_id": g(r, "file_number"),
            "memo_code": g(r, "memo_code"), "memo_text": g(r, "memo_text"), "sub_id": None,
        }
        for r in rows
    ]
    if not recs:
        return pl.DataFrame()
    df = pl.DataFrame(recs, schema_overrides={"amount": pl.Float64, "filing_id": pl.Int64, "sub_id": pl.Int64},
                      infer_schema_length=None, strict=False)
    df = df.with_columns(pl.col(c).cast(pl.String) for c in df.columns
                         if c not in ("amount", "filing_id", "sub_id"))
    return df.with_columns(
        pl.col("transaction_date_raw").str.slice(0, 10).str.to_date("%Y-%m-%d", strict=False).alias("transaction_date"),
    ).with_columns(
        (pl.col("memo_code") == "X").fill_null(False).alias("is_memo"),
        pl.lit(False).alias("is_refund"),
        pl.col("transaction_date").is_between(CYCLE_START, CYCLE_END).fill_null(False).alias("in_cycle"),
        pl.lit("efile").alias("source"), pl.lit("api_efile").alias("origin"),
        pl.lit(snapshot_date).str.to_date().alias("snapshot_date"),
    )


def merge_sources(bulk: pl.DataFrame, extra: pl.DataFrame) -> pl.DataFrame:
    """Union bulk rows with API rows, keeping one row per (committee_id, transaction_id).

    Within a key the row with the highest filing_id wins (an amendment supersedes the
    original), ties go to the bulk row. Rows with no transaction_id are never merged.
    Bulk rows get origin 'bulk'. Columns missing on either side are filled with null.
    """
    b = bulk.with_columns(pl.lit("bulk").alias("origin")) if "origin" not in bulk.columns else bulk
    df = pl.concat([b, extra], how="diagonal_relaxed") if extra.width else b
    key = ["committee_id", "transaction_id"]
    # Step by step (not one nested expression): nested window functions are very slow here.
    df = df.with_columns(pl.col("filing_id").fill_null(-1).alias("_f"))
    df = df.with_columns((pl.col("_f") == pl.col("_f").max().over(key)).alias("_latest"))
    df = df.with_columns((pl.col("_latest") & (pl.col("origin") == "bulk")).any().over(key).alias("_bulk_latest"))
    keep = pl.col("transaction_id").is_null() | (
        pl.col("_latest") & ((pl.col("origin") == "bulk") | ~pl.col("_bulk_latest"))
    )
    return df.filter(keep).drop("_f", "_latest", "_bulk_latest")


def receipts_only(df: pl.DataFrame) -> pl.DataFrame:
    """Keep rows that are money in to the filer (OTH_RECEIPT_PREFIXES) or refunds of it
    (REFUND_TYPES, kept so they can be netted). Drops the filer's own disbursements and
    conduit pass-throughs such as 24T/24I that show up in both bulk files."""
    tp = pl.col("TRANSACTION_TP") if "TRANSACTION_TP" in df.columns else pl.col("transaction_type")
    keep = pl.any_horizontal(
        *[tp.str.starts_with(p) for p in OTH_RECEIPT_PREFIXES], tp.is_in(REFUND_TYPES)
    ).fill_null(False)
    return df.filter(keep)


def parse_webk(data: bytes) -> pl.DataFrame:
    df = _parse(data, WEBK_COLUMNS)
    money = [c for c in WEBK_COLUMNS if c not in WEBK_TEXT]
    return df.with_columns(
        *(pl.col(c).cast(pl.Float64) for c in money),
        pl.col("CVG_END_DT").str.to_date("%m/%d/%Y", strict=False),
    )


def top_spenders(ie: pl.DataFrame, n: int = 50, outlier: float = 100_000_000) -> pl.DataFrame:
    """Top `n` committees by raw Schedule E amount, ignoring lines with |amount| >= outlier."""
    return (
        ie.filter(pl.col("committee_id").is_not_null() & (pl.col("amount").abs() < outlier))
        .group_by("committee_id")
        .agg(pl.col("committee_name").first(), pl.col("amount").sum().alias("ie_amount"))
        .sort(["ie_amount", "committee_id"], descending=[True, False])
        .head(n)
    )


def coverage(top: pl.DataFrame, receipts: pl.DataFrame, webk: pl.DataFrame, tol: float = 0.01) -> pl.DataFrame:
    """Per committee: itemized receipts + implied unitemized vs reported total receipts.

    Itemized = non-memo, non-refund rows. `itemized_persons` are `indiv` rows from
    individuals and organisations (entity_type not in COMMITTEE_ENTITIES); the FEC summary
    counts both as "individual contributions". `itemized_committee` is `oth` rows plus
    `indiv` rows whose donor is a committee entity. Unitemized receipts are not published
    in bulk files, so they are *implied*: reported individual contributions minus
    itemized persons, floored at zero. That term closes the individual gap by
    construction, so the real test is `unexplained` = reported total receipts -
    itemized(all) - implied unitemized; `pct_gap` = unexplained / total.
    `status` is pass when |pct_gap| <= tol. Causes of a gap are in docs/data-sources.md.
    """
    base = receipts.filter(~pl.col("is_memo") & ~pl.col("is_refund"))
    is_cmte = (pl.col("source") == "oth") | pl.col("entity_type").is_in(COMMITTEE_ENTITIES).fill_null(False)
    sums = base.group_by("committee_id").agg(
        pl.col("amount").filter(~is_cmte).sum().alias("itemized_persons"),
        pl.col("amount").filter(is_cmte).sum().alias("itemized_committee"),
        pl.len().alias("itemized_rows"),
    )
    w = webk.select(
        pl.col("CMTE_ID").alias("committee_id"), pl.col("CMTE_TP").alias("committee_type"),
        pl.col("TTL_RECEIPTS").alias("reported_total_receipts"),
        pl.col("INDV_CONTRIB").alias("reported_individual"),
        pl.col("CVG_END_DT").alias("coverage_end"),
    )
    num = ["itemized_persons", "itemized_committee", "itemized_rows"]
    return (
        top.join(w, on="committee_id", how="left").join(sums, on="committee_id", how="left")
        .with_columns(pl.col(num).fill_null(0))
        .with_columns(
            (pl.col("reported_individual") - pl.col("itemized_persons"))
            .clip(lower_bound=0).alias("implied_unitemized")
        )
        .with_columns(
            (pl.col("reported_total_receipts") - pl.col("itemized_persons")
             - pl.col("itemized_committee")
             - pl.col("implied_unitemized")).alias("unexplained")
        )
        .with_columns(
            pl.when(pl.col("reported_total_receipts").abs() > 0)
            .then(pl.col("unexplained") / pl.col("reported_total_receipts")).alias("pct_gap")
        )
        .with_columns(
            pl.when(pl.col("reported_total_receipts").is_null()).then(pl.lit("no_summary_row"))
            .when(pl.col("pct_gap").abs() <= tol).then(pl.lit("pass"))
            .when(pl.col("reported_total_receipts").abs() == 0).then(pl.lit("no_receipts_reported"))
            .otherwise(pl.lit("fail")).alias("status")
        )
    )
