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
        cut = line.find(b"|")
        if cut != -1 and line[:cut] in wanted:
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


def normalise_efile(
    rows: list[dict], snapshot_date: str, *, latest_only: bool = True, cycle_only: bool = True
) -> pl.DataFrame:
    """OpenFEC /schedules/schedule_a/efile/ results -> the same columns as `normalise_receipts`.

    Efile rows have no sub_id and no bulk-style transaction type (`line_number` is kept
    instead); they come from raw e-filings, ahead of FEC processing. The endpoint also
    returns lines from superseded originals and from before the cycle, so by default only
    rows of the most recent filing of each report (`filing.most_recent`) dated 2025-2026
    are returned. Use `superseded_filings` on the unfiltered result to find the filings an
    amendment replaced (`latest_only=False, cycle_only=False`).
    """
    def g(r, k):
        v = r.get(k)
        return None if v in ("", None) else v

    recs = []
    for r in rows:
        f = r.get("filing") or {}
        recs.append({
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
            "filing_most_recent": bool(f.get("most_recent", True)),
            "amendment_chain": [int(x) for x in (f.get("amendment_chain") or [])],
            "coverage_start": g(f, "coverage_start_date"), "coverage_end": g(f, "coverage_end_date"),
        })
    if not recs:
        return pl.DataFrame()
    df = pl.DataFrame(recs, schema_overrides={"amount": pl.Float64, "filing_id": pl.Int64, "sub_id": pl.Int64,
                                              "amendment_chain": pl.List(pl.Int64)},
                      infer_schema_length=None, strict=False)
    keep_types = ("amount", "filing_id", "sub_id", "amendment_chain", "filing_most_recent")
    df = df.with_columns(pl.col(c).cast(pl.String) for c in df.columns if c not in keep_types)
    df = df.with_columns(
        pl.col("transaction_date_raw").str.slice(0, 10).str.to_date("%Y-%m-%d", strict=False).alias("transaction_date"),
    ).with_columns(
        (pl.col("memo_code") == "X").fill_null(False).alias("is_memo"),
        pl.lit(False).alias("is_refund"),
        pl.col("transaction_date").is_between(CYCLE_START, CYCLE_END).fill_null(False).alias("in_cycle"),
        pl.lit("efile").alias("source"), pl.lit("api_efile").alias("origin"),
        pl.lit(snapshot_date).str.to_date().alias("snapshot_date"),
    )
    if latest_only:
        df = df.filter(pl.col("filing_most_recent"))
    if cycle_only:
        df = df.filter(pl.col("in_cycle"))
    return df


REPORT_FORMS = ("F3", "F3X", "F3P")  # reports that carry Schedule A receipts


def normalise_filings(rows: list[dict]) -> pl.DataFrame:
    """OpenFEC /committee/{id}/filings/ results -> the columns `superseded_filings` reads.

    One row per report filing (forms F3, F3X, F3P; 24/48-hour notices and letters are
    left out). `report_type` holds the form type, so filings of one report share it
    whatever their amendment indicator. This covers every top-50 committee, not only the
    ones whose e-filed lines were pulled.
    """
    recs = [{
        "committee_id": r.get("committee_id"), "filing_id": r.get("file_number"),
        "filing_most_recent": bool(r.get("most_recent", True)),
        "amendment_chain": [int(x) for x in (r.get("amendment_chain") or [])],
        "report_type": r.get("form_type"),
        "coverage_start": (r.get("coverage_start_date") or "")[:10] or None,
        "coverage_end": (r.get("coverage_end_date") or "")[:10] or None,
    } for r in rows if r.get("form_type") in REPORT_FORMS and r.get("file_number") is not None]
    schema = {"committee_id": pl.String, "filing_id": pl.Int64, "filing_most_recent": pl.Boolean,
              "amendment_chain": pl.List(pl.Int64), "report_type": pl.String,
              "coverage_start": pl.String, "coverage_end": pl.String}
    return pl.DataFrame(recs, schema=schema)


def replaced_in_data(sup: pl.DataFrame, filings: pl.DataFrame, present: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Split superseded filings (from `normalise_filings`) into those safe to drop and those to keep.

    A superseded filing is dropped only when another filing of the same report (same
    committee, form and coverage period) is in our data (`present`: committee_id,
    filing_id of bulk or API rows). Otherwise the original is the only copy of those lines
    we have (the amendment came after the bulk snapshot and was not pulled), so it is kept.
    Seen 2026-12-04: dropping VoteVets' amended originals without their amendments took it
    from 27% to 55% short. Returns (drop, kept).
    """
    keys = ["committee_id", "filing_id"]
    report = ["committee_id", "report_type", "coverage_start", "coverage_end"]
    f = filings.select(*keys, "report_type", "coverage_start", "coverage_end").unique(keys)
    s = sup.select(keys).join(f, on=keys, how="left")
    sib = f.join(present.select(keys).unique(), on=keys, how="semi").select(*report, pl.col("filing_id").alias("_sib"))
    hit = (s.drop_nulls(report).join(sib, on=report)
           .filter(pl.col("_sib") != pl.col("filing_id")).select(keys).unique())
    return s.join(hit, on=keys, how="semi").select(keys), s.join(hit, on=keys, how="anti").select(keys)


def pull_decision(lines: int | None, max_rows: int) -> tuple[bool, str | None]:
    """Whether to pull a committee's e-filed lines, and the note for the coverage csv."""
    if lines is None:
        return False, "no efile count (404 or empty answer)"
    if lines > max_rows:
        return False, f"skipped: {lines} efile lines (> {max_rows})"
    return True, None


def superseded_filings(efile_all: pl.DataFrame) -> pl.DataFrame:
    """(committee_id, filing_id) pairs that a newer filing replaced, from unfiltered efile rows.

    A row of a non-latest filing marks its own filing; a row of the latest filing marks
    every other filing in its amendment chain. The API's flags are not always consistent:
    two filings of the same report (same committee, form and coverage period) can both say
    `most_recent` with chains that do not name each other. Then only the highest filing
    number is kept and the others are marked superseded too.
    """
    if efile_all.is_empty():
        return pl.DataFrame(schema={"committee_id": pl.String, "filing_id": pl.Int64})
    old = efile_all.filter(~pl.col("filing_most_recent")).select("committee_id", "filing_id")
    chain = (
        efile_all.filter(pl.col("filing_most_recent")).select("committee_id", "filing_id", "amendment_chain")
        .explode("amendment_chain").filter(pl.col("amendment_chain") != pl.col("filing_id"))
        .select("committee_id", pl.col("amendment_chain").alias("filing_id"))
    )
    report = ["committee_id", "_form", "coverage_start", "coverage_end"]
    same_period = (
        efile_all.filter(pl.col("filing_most_recent"))
        .with_columns(pl.col("report_type").str.replace(r"[NAT]$", "").fill_null("").alias("_form"))
        .drop_nulls(["coverage_start", "coverage_end", "filing_id"])
        .select(*report, "filing_id").unique()
        .filter(pl.col("filing_id") < pl.col("filing_id").max().over(report))
        .select("committee_id", "filing_id")
    )
    return pl.concat([old, chain, same_period]).drop_nulls().unique()


def within_summary_period(extra: pl.DataFrame, webk: pl.DataFrame) -> pl.DataFrame:
    """Drop API rows from filings whose coverage ends after the committee's bulk summary
    (webk CVG_END_DT), so itemized rows and the reported total cover the same period.
    Rows of committees with no summary row, or with no coverage end, are kept."""
    if extra.is_empty():
        return extra
    ends = webk.select(pl.col("CMTE_ID").alias("committee_id"), pl.col("CVG_END_DT").alias("_summary_end"))
    out = extra.join(ends, on="committee_id", how="left").with_columns(
        pl.col("coverage_end").str.slice(0, 10).str.to_date("%Y-%m-%d", strict=False).alias("_cov_end"))
    keep = pl.col("_summary_end").is_null() | pl.col("_cov_end").is_null() | (pl.col("_cov_end") <= pl.col("_summary_end"))
    return out.filter(keep).drop("_summary_end", "_cov_end")


def amended_bulk_filings(bulk: pl.DataFrame, extra: pl.DataFrame) -> pl.DataFrame:
    """(committee_id, filing_id) of bulk filings that a newer API amendment replaced, when
    the API's amendment chain does not say so.

    Seen on 2026-12-04 (C00928374): amendments filed after the bulk snapshot repeated the
    lines of an older bulk report, and their chains did not name it. A bulk filing counts as
    replaced when a newer API filing whose form is an amendment (report_type ending in A)
    repeats at least one of its lines exactly (transaction id, amount and date) and its
    coverage period holds the dates of all of the bulk filing's lines.
    """
    empty = pl.DataFrame(schema={"committee_id": pl.String, "filing_id": pl.Int64})
    if extra.is_empty() or bulk.is_empty():
        return empty
    line = ["committee_id", "transaction_id", "amount", "transaction_date"]
    amend = (
        extra.filter(pl.col("report_type").str.ends_with("A") & pl.col("transaction_id").is_not_null())
        .with_columns(pl.col("coverage_start").str.slice(0, 10).str.to_date("%Y-%m-%d", strict=False).alias("_cs"),
                      pl.col("coverage_end").str.slice(0, 10).str.to_date("%Y-%m-%d", strict=False).alias("_ce"))
        .drop_nulls(["_cs", "_ce"])
    )
    if amend.is_empty():
        return empty
    b = bulk.filter(pl.col("transaction_id").is_not_null())
    pairs = (
        b.select(*line, pl.col("filing_id").alias("bulk_filing"))
        .join(amend.select(*line, pl.col("filing_id").alias("api_filing"), "_cs", "_ce"), on=line)
        .filter(pl.col("api_filing") > pl.col("bulk_filing"))
        .select("committee_id", "bulk_filing", "api_filing", "_cs", "_ce").unique()
    )
    if pairs.is_empty():
        return empty
    span = b.group_by("committee_id", pl.col("filing_id").alias("bulk_filing")).agg(
        pl.col("transaction_date").min().alias("_d0"), pl.col("transaction_date").max().alias("_d1"))
    return (
        pairs.join(span, on=["committee_id", "bulk_filing"])
        .filter((pl.col("_d0") >= pl.col("_cs")) & (pl.col("_d1") <= pl.col("_ce")))
        .select("committee_id", pl.col("bulk_filing").alias("filing_id")).unique()
    )


def merge_sources(
    bulk: pl.DataFrame, extra: pl.DataFrame, superseded: pl.DataFrame | None = None, stats: dict | None = None,
) -> pl.DataFrame:
    """Union bulk rows with API (efile) rows without touching the bulk rows' own duplicates.

    Transaction ids are not unique across reports, so bulk is never deduped against bulk
    (its sub_id is the unique key). Only:
      - bulk and API rows of a filing that an amendment replaced (`superseded`) are dropped;
      - an API row is dropped when bulk already has the same (committee_id, transaction_id,
        filing_id): the same line of the same report. Bulk wins;
      - an API row is dropped when bulk has the same (committee_id, transaction_id) in a
        newer filing: bulk already carries a later version of that report;
      - an API row is dropped when surviving bulk rows have the same transaction (committee,
        transaction id, amount and date), whatever the filing;
      - an API row with no transaction id is dropped when bulk carries its filing.
    API rows are assumed already filtered to the latest filings (`normalise_efile`).
    Bulk rows get origin 'bulk'. If `stats` is given, it is filled with the number of rows
    each rule dropped, so a run can show them.
    """
    st = stats if stats is not None else {}
    b = bulk.with_columns(pl.lit("bulk").alias("origin")) if "origin" not in bulk.columns else bulk
    sup_keys = ["committee_id", "filing_id"]
    n = b.height
    if superseded is not None and superseded.height:
        b = b.join(superseded.select(sup_keys), on=sup_keys, how="anti")
    st["bulk_superseded"] = n - b.height
    if not extra.width:
        return b
    keys = ["committee_id", "transaction_id", "filing_id"]
    api = extra.drop("amendment_chain", strict=False)
    n = api.height
    if superseded is not None and superseded.height:
        api = api.join(superseded.select(sup_keys), on=sup_keys, how="anti")
    st["api_superseded"] = n - api.height
    has_tid = pl.col("transaction_id").is_not_null()
    bulk_keys = b.filter(pl.col("transaction_id").is_not_null()).select(keys).unique()
    newest_bulk = bulk_keys.group_by("committee_id", "transaction_id").agg(pl.col("filing_id").max().alias("_bulk_f"))
    api_t = api.filter(has_tid)
    n = api_t.height
    api_t = api_t.unique(subset=keys, keep="first", maintain_order=True)
    st["api_duplicate_lines"] = n - api_t.height
    n = api_t.height
    api_t = api_t.join(bulk_keys, on=keys, how="anti")
    st["api_same_line_in_bulk"] = n - api_t.height
    n = api_t.height
    api_t = (
        api_t.join(newest_bulk, on=["committee_id", "transaction_id"], how="left")
        .filter(pl.col("_bulk_f").is_null() | (pl.col("_bulk_f") < pl.col("filing_id")))
        .drop("_bulk_f")
    )
    st["api_older_than_bulk"] = n - api_t.height
    # Safety net: the same transaction (id, amount, date) already in surviving bulk rows.
    line = ["committee_id", "transaction_id", "amount", "transaction_date"]
    n = api_t.height
    api_t = api_t.join(b.filter(pl.col("transaction_id").is_not_null()).select(line).unique(), on=line, how="anti")
    st["api_same_transaction_in_bulk"] = n - api_t.height
    # Rows with no transaction id cannot be matched line by line: drop those of a filing bulk
    # already carries (bulk has the whole filing), keep the rest and count them.
    no_tid = api.filter(~has_tid)
    n = no_tid.height
    no_tid = no_tid.join(b.select("committee_id", "filing_id").unique(), on=["committee_id", "filing_id"], how="anti")
    st["api_no_tid_filing_in_bulk"] = n - no_tid.height
    st["api_no_tid_kept"] = no_tid.height
    api = pl.concat([api_t, no_tid], how="diagonal_relaxed")
    return pl.concat([b, api], how="diagonal_relaxed")


RECEIPT_FILES = {
    "individual": "receipts_individual_2026.parquet",
    "committee": "receipts_committee_2026.parquet",
    "api_efile": "receipts_api_efile_2026.parquet",
    "superseded": "receipts_superseded_filings_2026.parquet",
}


def load_receipts(pq_dir) -> pl.DataFrame:
    """The merged receipts table as the coverage check saw it, rebuilt from disk.

    Do not concatenate the receipts Parquet files by hand: bulk still holds filings that an
    amendment replaced. This drops them (superseded list written by 41_fec_api_receipts.py)
    and appends the API rows, which are already deduplicated against bulk.
    """
    from pathlib import Path
    d = Path(pq_dir)
    bulk = pl.concat([pl.read_parquet(d / RECEIPT_FILES["individual"]),
                      pl.read_parquet(d / RECEIPT_FILES["committee"])], how="diagonal_relaxed")
    sup_path, api_path = d / RECEIPT_FILES["superseded"], d / RECEIPT_FILES["api_efile"]
    sup = pl.read_parquet(sup_path) if sup_path.exists() else None
    b = merge_sources(bulk, pl.DataFrame(), sup)
    return pl.concat([b, pl.read_parquet(api_path)], how="diagonal_relaxed") if api_path.exists() else b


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
        .agg(pl.col("committee_name").min(), pl.col("amount").sum().alias("ie_amount"))
        .sort(["ie_amount", "committee_id"], descending=[True, False])
        .head(n)
    )


def coverage(top: pl.DataFrame, receipts: pl.DataFrame, webk: pl.DataFrame, tol: float = 0.01) -> pl.DataFrame:
    """Per committee: itemized receipts + implied unitemized vs reported total receipts.

    Itemized = non-memo, non-refund rows. `itemized_persons` are `indiv` rows from
    individuals and organisations (entity_type not in COMMITTEE_ENTITIES).
    `itemized_committee` is `oth` rows plus `indiv` rows whose donor is a committee entity.
    Unitemized receipts are not published in bulk files, so they are *implied*: reported
    individual contributions (webk INDV_CONTRIB) minus itemized persons, floored at zero.
    That term can also absorb itemized individual lines we are missing, and INDV_CONTRIB
    does not reliably include organisations (MAGA Inc. reports 0 against $430M itemized),
    so `pct_gap_itemized_only` = (total - itemized) / total is reported beside it: the gap
    with no implied term, an upper bound.
    The test is `unexplained` = reported total receipts - itemized(all) - implied
    unitemized; `pct_gap` = unexplained / total; `status` is pass when |pct_gap| <= tol.
    Causes of a gap are in docs/data-sources.md.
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
            .then(pl.col("unexplained") / pl.col("reported_total_receipts")).alias("pct_gap"),
            pl.when(pl.col("reported_total_receipts").abs() > 0)
            .then((pl.col("reported_total_receipts") - pl.col("itemized_persons") - pl.col("itemized_committee"))
                  / pl.col("reported_total_receipts")).alias("pct_gap_itemized_only"),
        )
        .with_columns(
            pl.when(pl.col("reported_total_receipts").is_null()).then(pl.lit("no_summary_row"))
            .when(pl.col("pct_gap").abs() <= tol).then(pl.lit("pass"))
            .when(pl.col("reported_total_receipts").abs() == 0).then(pl.lit("no_receipts_reported"))
            .otherwise(pl.lit("fail")).alias("status")
        )
    )
