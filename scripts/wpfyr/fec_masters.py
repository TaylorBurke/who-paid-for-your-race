"""Parse FEC bulk master files (pipe-delimited, no header row) into tidy polars frames.

Pure functions, no network. The download/orchestration lives in
scripts/gather/10_fec_masters.py.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

import polars as pl

# The FEC publishes header CSVs for cn, cm and ccl only. weball/webl (candidate
# summary) have no header file, so their 30-column layout is pinned here, taken
# from the FEC candidate summary file description and checked against the data.
WEB_COLUMNS = [
    "CAND_ID", "CAND_NAME", "CAND_ICI", "PTY_CD", "CAND_PTY_AFFILIATION",
    "TTL_RECEIPTS", "TRANS_FROM_AUTH", "TTL_DISB", "TRANS_TO_AUTH",
    "COH_BOP", "COH_COP", "CAND_CONTRIB", "CAND_LOANS", "OTHER_LOANS",
    "CAND_LOAN_REPAY", "OTHER_LOAN_REPAY", "DEBTS_OWED_BY", "TTL_INDIV_CONTRIB",
    "CAND_OFFICE_ST", "CAND_OFFICE_DISTRICT", "SPEC_ELECTION", "PRIM_ELECTION",
    "RUN_ELECTION", "GEN_ELECTION", "GEN_ELECTION_PERCENT",
    "OTHER_POL_CMTE_CONTRIB", "POL_PTY_CONTRIB", "CVG_END_DT",
    "INDIV_REFUNDS", "CMTE_REFUNDS",
]
WEB_MONEY = [
    "TTL_RECEIPTS", "TRANS_FROM_AUTH", "TTL_DISB", "TRANS_TO_AUTH", "COH_BOP",
    "COH_COP", "CAND_CONTRIB", "CAND_LOANS", "OTHER_LOANS", "CAND_LOAN_REPAY",
    "OTHER_LOAN_REPAY", "DEBTS_OWED_BY", "TTL_INDIV_CONTRIB",
    "OTHER_POL_CMTE_CONTRIB", "POL_PTY_CONTRIB", "INDIV_REFUNDS", "CMTE_REFUNDS",
]
WEB_FLOAT = ["GEN_ELECTION_PERCENT"]
WEB_DATE = ["CVG_END_DT"]

# table name -> (zip stem prefix, header file or None)
TABLES = {
    "cn": {"header": "cn_header_file.csv"},
    "cm": {"header": "cm_header_file.csv"},
    "ccl": {"header": "ccl_header_file.csv"},
    "weball": {"header": None},
    "webl": {"header": None},
}


def parse_header(text: str) -> list[str]:
    """Column names from a one-line FEC header CSV, upper-cased and stripped."""
    rows = list(csv.reader(io.StringIO(text.strip())))
    if len(rows) != 1 or not rows[0]:
        raise ValueError("header file must be exactly one non-empty line")
    cols = [c.strip().upper() for c in rows[0]]
    if len(set(cols)) != len(cols) or any(not c for c in cols):
        raise ValueError(f"bad header columns: {cols}")
    return cols


def columns_for(table: str, header_text: str | None) -> list[str]:
    if table in ("weball", "webl"):
        return list(WEB_COLUMNS)
    if header_text is None:
        raise ValueError(f"{table} needs its header file")
    return parse_header(header_text)


def parse_pipe(source: str | Path | bytes, columns: list[str]) -> pl.DataFrame:
    """Parse a headerless pipe-delimited FEC file into a string-typed frame.

    Raises if any row has a different field count than `columns` (a layout
    change upstream must fail loudly rather than shift columns silently).
    FEC text is not guaranteed UTF-8, so bad bytes are replaced, and quotes
    are literal characters (committee names contain them).
    """
    data = source if isinstance(source, bytes) else Path(source).read_bytes()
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
    # empty strings -> null, strip padding
    return df.with_columns(pl.all().str.strip_chars().replace("", None))


def tidy(table: str, df: pl.DataFrame) -> pl.DataFrame:
    """Type the columns: money and percentages as floats, CVG_END_DT as a date."""
    if table not in ("weball", "webl"):
        return df
    return df.with_columns(
        *(pl.col(c).cast(pl.Float64) for c in WEB_MONEY + WEB_FLOAT),
        pl.col("CVG_END_DT").str.to_date("%m/%d/%Y"),
    )
