import io
from datetime import date

import polars as pl
import pytest

from wpfyr.fec_receipts import (
    ITEMIZED_COLUMNS, WEBK_COLUMNS, coverage, normalise_receipts, receipts_only,
    parse_webk, stream_filter, top_spenders,
)


def row(cmte, tp="15", amt="100", dt="03152026", memo="", other="", name="DOE, JANE", sub="1"):
    f = dict.fromkeys(ITEMIZED_COLUMNS, "")
    f.update(CMTE_ID=cmte, AMNDT_IND="N", RPT_TP="Q1", TRANSACTION_TP=tp, ENTITY_TP="IND",
             NAME=name, CITY="TULSA", STATE="OK", ZIP_CODE="74101", EMPLOYER="ACME",
             OCCUPATION="ENGINEER", TRANSACTION_DT=dt, TRANSACTION_AMT=amt, OTHER_ID=other,
             MEMO_CD=memo, SUB_ID=sub, IMAGE_NUM="2026X", FILE_NUM="9")
    return "|".join(f[c] for c in ITEMIZED_COLUMNS) + "\n"


def stream(*rows):
    return io.BytesIO("".join(rows).encode())


def test_stream_filter_keeps_only_wanted_committees():
    df = stream_filter(stream(row("C1"), row("C2"), row("C1", sub="2")), ["C1"], batch_lines=1)
    assert df["SUB_ID"].to_list() == ["1", "2"]
    assert df.width == len(ITEMIZED_COLUMNS)


def test_stream_filter_no_match_has_schema():
    df = stream_filter(stream(row("C2")), ["C1"])
    assert df.height == 0 and df.columns == ITEMIZED_COLUMNS


def test_stream_filter_bad_width_raises():
    with pytest.raises(ValueError):
        stream_filter(io.BytesIO(b"C1|a|b\n"), ["C1"])


def test_normalise_flags_and_types():
    raw = stream_filter(stream(
        row("C1", amt="250.5"), row("C1", tp="22Y", amt="50"), row("C1", memo="X"),
        row("C1", dt="12312024"), row("C1", dt="bad"),
    ), ["C1"])
    df = normalise_receipts(raw, "indiv", "2026-11-30")
    assert df["amount"][0] == 250.5
    assert df["transaction_date"][0] == date(2026, 3, 15)
    assert df["is_refund"].to_list() == [False, True, False, False, False]
    assert df["is_memo"].to_list() == [False, False, True, False, False]
    assert df["in_cycle"].to_list() == [True, True, True, False, False]
    assert df["transaction_date"][4] is None
    assert {"name", "city", "state", "zip", "employer", "occupation", "other_id", "image_num",
            "sub_id", "amendment_ind", "memo_text", "transaction_type"} <= set(df.columns)
    with pytest.raises(ValueError):
        normalise_receipts(raw, "x", "2026-11-30")


def test_receipts_only_drops_disbursements():
    raw = stream_filter(stream(row("C1", tp="15"), row("C1", tp="24K"), row("C1", tp="18G"),
                               row("C1", tp="22Z"), row("C1", tp="31"), row("C1", tp="24T")), ["C1"])
    assert receipts_only(raw)["TRANSACTION_TP"].to_list() == ["15", "18G", "22Z", "31"]


def webk_line(cid, total, indv):
    f = ["0"] * len(WEBK_COLUMNS)
    f[0], f[1], f[2], f[3], f[4] = cid, "NAME", "O", "U", "M"
    f[5], f[7], f[-1] = str(total), str(indv), "10/14/2026"
    return "|".join(f) + "\n"


def test_parse_webk_and_width_check():
    df = parse_webk((webk_line("C1", 1000, 800)).encode())
    assert df["TTL_RECEIPTS"][0] == 1000.0 and df["CVG_END_DT"][0] == date(2026, 10, 14)
    with pytest.raises(ValueError):
        parse_webk(b"C1|too|few\n")


def test_top_spenders_excludes_outliers():
    ie = pl.DataFrame({
        "committee_id": ["C1", "C1", "C2", "C3", None],
        "committee_name": ["A", "A", "B", "C", "D"],
        "amount": [10.0, 5.0, 12.0, 9e9, 99.0],
    })
    t = top_spenders(ie, 2)
    assert t["committee_id"].to_list() == ["C1", "C2"] and t["ie_amount"].to_list() == [15.0, 12.0]


def test_coverage_pass_fail_and_missing():
    recs = normalise_receipts(stream_filter(stream(
        row("C1", amt="600"), row("C1", amt="400", memo="X"), row("C1", tp="22Y", amt="50"),
        row("C2", amt="100", other="C9", tp="15"),
    ), ["C1", "C2"]), "indiv", "2026-11-30")
    webk = parse_webk((webk_line("C1", 1000, 900) + webk_line("C2", 500, 0)).encode())
    top = pl.DataFrame({"committee_id": ["C1", "C2", "C3"], "committee_name": list("ABC"),
                        "ie_amount": [3.0, 2.0, 1.0]})
    c = coverage(top, recs, webk).sort("committee_id")
    c1 = c.row(0, named=True)
    assert c1["itemized_persons"] == 600  # memo and refund rows excluded
    assert c1["implied_unitemized"] == 300
    assert c1["unexplained"] == 100 and c1["status"] == "fail"  # 10% unexplained
    assert c.row(1, named=True)["status"] == "fail"  # 100 itemized of 500
    assert c.row(2, named=True)["status"] == "no_summary_row"
    ok = coverage(top.head(1), recs, parse_webk(webk_line("C1", 900, 900).encode()))
    assert ok["status"][0] == "pass"


def test_coverage_splits_committee_donors():
    raw = stream_filter(stream(row("C1", amt="600"), row("C1", amt="300")), ["C1"])
    raw = raw.with_columns(
        pl.when(pl.col("AMNDT_IND").is_not_null()).then(pl.Series(["IND", "PAC"])).alias("ENTITY_TP")
    )
    recs = normalise_receipts(raw, "indiv", "2026-11-30")
    top = pl.DataFrame({"committee_id": ["C1"], "committee_name": ["A"], "ie_amount": [1.0]})
    c = coverage(top, recs, parse_webk(webk_line("C1", 1000, 800).encode())).row(0, named=True)
    assert (c["itemized_persons"], c["itemized_committee"]) == (600, 300)
    assert c["implied_unitemized"] == 200 and c["unexplained"] == -100


def test_coverage_keeps_rows_with_null_entity_type_and_does_not_net_refunds():
    raw = stream_filter(stream(row("C1", amt="600"), row("C1", amt="300"), row("C1", tp="22Y", amt="50")), ["C1"])
    raw = raw.with_columns(pl.Series("ENTITY_TP", [None, "PAC", "IND"], dtype=pl.String))
    recs = normalise_receipts(raw, "indiv", "2026-11-30")
    top = pl.DataFrame({"committee_id": ["C1"], "committee_name": ["A"], "ie_amount": [1.0]})
    c = coverage(top, recs, parse_webk(webk_line("C1", 900, 600).encode())).row(0, named=True)
    assert (c["itemized_persons"], c["itemized_committee"]) == (600, 300)
    assert c["unexplained"] == 0 and c["status"] == "pass"


def test_api_cache_path_ignores_key(tmp_path, monkeypatch):
    from wpfyr.fec_api import cache_path
    monkeypatch.setenv("WPFYR_RAW_DIR", str(tmp_path))
    a = cache_path("/x/y", {"a": 1, "api_key": "S1"})
    assert a == cache_path("/x/y", {"api_key": "S2", "a": 1}) and "S1" not in str(a)


def test_api_pages_follow_page_numbers_and_keysets(tmp_path, monkeypatch):
    from wpfyr.fec_api import FecApi
    monkeypatch.setenv("WPFYR_RAW_DIR", str(tmp_path))
    api = FecApi(key="K", min_interval=0)
    seen = []

    def fake(endpoint, params, **kw):
        seen.append(dict(params))
        if endpoint == "efile":
            p = params.get("page", 1)
            return {"results": [p], "pagination": {"page": p, "pages": 3}}
        if "last_index" not in params:
            return {"results": [1], "pagination": {"last_indexes": {"last_index": "9"}}}
        return {"results": []}

    monkeypatch.setattr(api, "get", fake)
    assert list(api.pages("efile", {})) == [[1], [2], [3]]
    assert list(api.pages("proc", {})) == [[1]] and seen[-1]["last_index"] == "9"


def efile_row(cid, tid, filing, amt, date_="2026-03-15", most_recent=True, chain=None, ent="IND",
              form="F3XA", start="2026-01-01", end="2026-03-31"):
    return {"committee_id": cid, "transaction_id": tid, "file_number": filing, "contribution_receipt_amount": amt,
            "contribution_receipt_date": date_, "entity_type": ent, "report_type": form,
            "filing": {"most_recent": most_recent, "amendment_chain": chain or [filing],
                       "coverage_start_date": start, "coverage_end_date": end}}


def bulk_df(rows):
    """rows: (committee, tid, filing, sub_id, amount)"""
    raw = stream_filter(stream(*[row(c, amt=str(a), sub=str(sid)) for c, _, _, sid, a in rows]), sorted({r[0] for r in rows}))
    df = normalise_receipts(raw, "indiv", "2026-11-30")
    return df.with_columns(pl.Series("transaction_id", [r[1] for r in rows]),
                           pl.Series("filing_id", [r[2] for r in rows], dtype=pl.Int64))


def test_efile_keeps_only_latest_filing_and_cycle():
    from wpfyr.fec_receipts import normalise_efile
    rows = [efile_row("C1", "T1", 5, 10.0, most_recent=False, chain=[5, 6]),
            efile_row("C1", "T1", 6, 12.0, chain=[5, 6]),
            efile_row("C1", "T9", 6, 7.0, date_="2024-05-01", chain=[5, 6])]
    out = normalise_efile(rows, "2026-11-30")
    assert out["amount"].to_list() == [12.0]
    assert normalise_efile(rows, "2026-11-30", latest_only=False, cycle_only=False).height == 3


def test_superseded_filings_from_old_rows_and_chain():
    from wpfyr.fec_receipts import normalise_efile, superseded_filings
    allr = normalise_efile([efile_row("C1", "T1", 5, 10.0, most_recent=False, chain=[5, 6]),
                            efile_row("C1", "T2", 6, 12.0, chain=[4, 5, 6])], "2026-11-30",
                           latest_only=False, cycle_only=False)
    assert sorted(superseded_filings(allr)["filing_id"].to_list()) == [4, 5]


def test_merge_never_dedupes_bulk_against_bulk():
    from wpfyr.fec_receipts import merge_sources
    bulk = bulk_df([("C1", "T1", 5, 1, 100), ("C1", "T1", 6, 2, 200)])  # same tid, two reports
    assert merge_sources(bulk, pl.DataFrame()).height == 2
    assert merge_sources(bulk, pl.DataFrame())["amount"].sum() == 300


def test_merge_api_rows_vs_bulk_and_amendment_chain():
    from wpfyr.fec_receipts import merge_sources, normalise_efile, superseded_filings
    bulk = bulk_df([("C1", "T1", 5, 1, 100), ("C1", "T2", 5, 2, 50)])
    rows = [efile_row("C1", "T1", 5, 100.0),                       # same line, same filing: bulk wins
            efile_row("C1", "T3", 7, 900.0, start="2026-04-01", end="2026-04-30")]  # new line, next report
    extra = normalise_efile(rows, "2026-11-30")
    m = merge_sources(bulk, extra, superseded_filings(normalise_efile(rows, "2026-11-30", latest_only=False, cycle_only=False)))
    assert sorted(m["amount"].to_list()) == [50.0, 100.0, 900.0] and m["origin"].to_list().count("api_efile") == 1
    # an amendment (filing 8) replaces filing 5 wholesale: the bulk rows of filing 5 go
    amend = [efile_row("C1", "T1", 8, 120.0, chain=[5, 8])]
    m2 = merge_sources(bulk, normalise_efile(amend, "2026-11-30"),
                       superseded_filings(normalise_efile(amend, "2026-11-30", latest_only=False, cycle_only=False)))
    assert m2["amount"].to_list() == [120.0]


def test_superseded_when_two_filings_of_one_report_both_claim_latest():
    # Seen in the API (C00487470, May 2026): filings 1999931 and 2004933 both said
    # most_recent, chains naming only themselves, same form and coverage period.
    from wpfyr.fec_receipts import normalise_efile, superseded_filings
    may = {"start": "2026-05-01", "end": "2026-05-31"}
    allr = normalise_efile([efile_row("C1", "T1", 10, 4.8e6, **may),
                            efile_row("C1", "T1", 12, 4.8e6, **may, form="F3XN"),
                            efile_row("C1", "T2", 11, 5.0, start="2026-06-01", end="2026-06-30"),
                            efile_row("C2", "T1", 9, 1.0, **may)], "2026-11-30",
                           latest_only=False, cycle_only=False)
    assert superseded_filings(allr).rows() == [("C1", 10)]


def test_merge_drops_api_rows_superseded_or_older_than_bulk():
    from wpfyr.fec_receipts import merge_sources, normalise_efile, superseded_filings
    may = {"start": "2026-05-01", "end": "2026-05-31"}
    bulk = bulk_df([("C1", "T1", 12, 1, 4_800_000), ("C1", "T5", 3, 2, 10)])
    rows = [efile_row("C1", "T1", 10, 4.8e6, **may),   # older version of a line bulk has in filing 12
            efile_row("C1", "T7", 10, 50.0, **may),    # same old filing, line not in bulk
            efile_row("C1", "T8", 12, 60.0, **may),    # newest filing, line not in bulk: kept
            efile_row("C1", "T5", 4, 20.0, start="2026-06-01", end="2026-06-30")]  # newer than bulk's T5: kept
    allr = normalise_efile(rows, "2026-11-30", latest_only=False, cycle_only=False)
    m = merge_sources(bulk, normalise_efile(rows, "2026-11-30"), superseded_filings(allr))
    assert sorted(m["amount"].to_list()) == [10.0, 20.0, 60.0, 4_800_000.0]
    # without the same-period rule, the older-than-bulk check alone still drops T1
    m2 = merge_sources(bulk, normalise_efile(rows[:1], "2026-11-30"), None)
    assert m2["amount"].sum() == 4_800_010


def test_within_summary_period_drops_filings_after_the_bulk_summary():
    from wpfyr.fec_receipts import normalise_efile, within_summary_period
    rows = [efile_row("C1", "T1", 1, 1.0, start="2026-10-01", end="2026-10-14"),
            efile_row("C1", "T2", 2, 2.0, date_="2026-11-01", start="2026-10-15", end="2026-11-23"),
            efile_row("C2", "T3", 3, 3.0, start="2026-10-15", end="2026-11-23")]   # no summary row: kept
    webk = pl.DataFrame({"CMTE_ID": ["C1"], "CVG_END_DT": [date(2026, 10, 14)]})
    out = within_summary_period(normalise_efile(rows, "2026-12-04"), webk)
    assert sorted(out["amount"].to_list()) == [1.0, 3.0]


def test_merge_reports_rows_dropped_per_rule():
    from wpfyr.fec_receipts import merge_sources, normalise_efile, superseded_filings
    may = {"start": "2026-05-01", "end": "2026-05-31"}
    bulk = bulk_df([("C1", "T1", 10, 1, 5), ("C1", "T2", 20, 2, 6)])
    rows = [efile_row("C1", "T1", 10, 5.0, **may), efile_row("C1", "T1", 12, 5.0, **may),  # 10 superseded by 12
            efile_row("C1", "T2", 15, 6.0, start="2026-06-01", end="2026-06-30")]       # bulk has T2 in newer 20
    allr = normalise_efile(rows, "2026-11-30", latest_only=False, cycle_only=False)
    st = {}
    m = merge_sources(bulk, normalise_efile(rows, "2026-11-30"), superseded_filings(allr), st)
    assert st == {"bulk_superseded": 1, "api_superseded": 1, "api_duplicate_lines": 0,
                  "api_same_line_in_bulk": 0, "api_older_than_bulk": 1, "api_same_transaction_in_bulk": 0,
                  "api_no_tid_filing_in_bulk": 0, "api_no_tid_kept": 0}
    assert sorted(m["amount"].to_list()) == [5.0, 6.0]


def test_load_receipts_drops_superseded_bulk_and_appends_api(tmp_path):
    from wpfyr.fec_receipts import RECEIPT_FILES, load_receipts
    bulk = bulk_df([("C1", "T1", 10, 1, 5), ("C1", "T2", 11, 2, 6)])
    bulk.write_parquet(tmp_path / RECEIPT_FILES["individual"])
    bulk.head(0).write_parquet(tmp_path / RECEIPT_FILES["committee"])
    pl.DataFrame({"committee_id": ["C1"], "filing_id": [10]}).write_parquet(tmp_path / RECEIPT_FILES["superseded"])
    api = bulk.head(1).with_columns(pl.lit(12, pl.Int64).alias("filing_id"), pl.lit(7.0).alias("amount"),
                                    pl.lit("api_efile").alias("origin"))
    api.write_parquet(tmp_path / RECEIPT_FILES["api_efile"])
    out = load_receipts(tmp_path)
    assert sorted(zip(out["origin"].to_list(), out["amount"].to_list())) == [("api_efile", 7.0), ("bulk", 6.0)]


def test_amended_bulk_filings_when_chain_is_silent():
    # Seen 2026-12-04 (C00928374): API amendment 20 repeats lines of older bulk filing 10
    # (same id, amount, date) and covers all its dates, but its chain does not name 10.
    from wpfyr.fec_receipts import amended_bulk_filings, merge_sources, normalise_efile
    bulk = bulk_df([("C1", "T1", 10, 1, 750_000), ("C1", "T2", 10, 2, 3_000_000),
                    ("C1", "T9", 5, 3, 100)])                                  # another report
    rows = [efile_row("C1", "T1", 20, 750_000.0), efile_row("C1", "T2", 20, 3_000_000.0),
            efile_row("C1", "T3", 20, 50.0)]
    extra = normalise_efile(rows, "2026-12-04")
    amended = amended_bulk_filings(bulk, extra)
    assert amended.rows() == [("C1", 10)]
    m = merge_sources(bulk, extra, amended)
    assert sorted(m["amount"].to_list()) == [50.0, 100.0, 750_000.0, 3_000_000.0]
    # not an amendment form, or coverage not holding the bulk dates: no replacement
    assert amended_bulk_filings(bulk, normalise_efile([dict(r, report_type="F3XN") for r in rows], "2026-12-04")).height == 0
    narrow = [efile_row("C1", "T1", 20, 750_000.0, start="2026-04-01", end="2026-06-30")]
    assert amended_bulk_filings(bulk, normalise_efile(narrow, "2026-12-04")).height == 0


def test_merge_safety_net_drops_same_transaction_in_other_filing():
    from wpfyr.fec_receipts import merge_sources, normalise_efile
    bulk = bulk_df([("C1", "T1", 10, 1, 500)])
    st = {}
    m = merge_sources(bulk, normalise_efile([efile_row("C1", "T1", 30, 500.0, start="2026-04-01", end="2026-04-30")],
                                            "2026-12-04"), None, st)
    assert m["amount"].to_list() == [500.0] and st["api_same_transaction_in_bulk"] == 1


def test_stream_filter_ignores_lines_without_separator():
    assert stream_filter(io.BytesIO(b"garbage\n"), ["garbag"]).height == 0


def test_top_spenders_name_is_deterministic():
    ie = pl.DataFrame({"committee_id": ["C1", "C1"], "committee_name": ["B NAME", "A NAME"], "amount": [1.0, 1.0]})
    assert top_spenders(ie)["committee_name"][0] == "A NAME"


def test_cache_key_has_date_and_fetch_all_handles_404_and_truncation(tmp_path, monkeypatch):
    from wpfyr.fec_api import FecApi, cache_path, count_of, fetch_all
    monkeypatch.setenv("WPFYR_RAW_DIR", str(tmp_path))
    assert cache_path("/x", {"a": 1}, tag="2026-11-30") != cache_path("/x", {"a": 1}, tag="2026-12-01")
    assert count_of({"results": [], "pagination": {}}) is None
    api = FecApi(key="K", min_interval=0)
    calls = []

    def fake(endpoint, params, use_cache=True):
        calls.append((params.get("per_page"), use_cache))
        if params.get("per_page") == 1:
            return {"results": [0], "pagination": {"count": 3}}
        # a stale cached chain is short; a live fetch is complete
        return {"results": [1, 2] if use_cache else [1, 2, 3], "pagination": {"page": 1, "pages": 1}}

    monkeypatch.setattr(api, "get", fake)
    rows, expected, note = fetch_all(api, "e", {"per_page": 100})
    assert (len(rows), expected, note) == (3, 3, None) and calls[0] == (1, False)
    monkeypatch.setattr(api, "get", lambda e, p, use_cache=True: {"results": [], "pagination": {}})
    assert fetch_all(api, "e", {"per_page": 100}) == ([], None, "no count (404 or empty answer)")


def test_record_file_refuses_key_and_records_checksum(tmp_path, monkeypatch):
    from wpfyr.provenance import record_file
    monkeypatch.setenv("WPFYR_RAW_DIR", str(tmp_path))
    f = tmp_path / "a.parquet"; f.write_bytes(b"abc")
    m = tmp_path / "m.json"
    record_file(f, "https://x/v1/e/?min_date=2025", license="pd", notes="n", manifest_path=m)
    import json
    e = json.loads(m.read_text())["files"]["a.parquet"]
    assert e["bytes"] == 3 and len(e["sha256"]) == 64
    with pytest.raises(ValueError):
        record_file(f, "https://x/?api_key=S", license="pd", manifest_path=m)


def test_redact_strips_key_from_urls():
    from wpfyr.fec_api import redact
    assert redact("u?api_key=SECRET&a=1") == "u?api_key=REDACTED&a=1"
    assert "SECRET" not in redact(RuntimeError("bad https://h/?a=1&api_key=SECRET"))


# ---- review panel 2026-12-04 (PR #49) ----

def _top(*cids):
    return pl.DataFrame({"committee_id": list(cids), "committee_name": list(cids), "ie_amount": [1.0] * len(cids)})


@pytest.mark.parametrize("itemized,status", [("990", "pass"), ("1010", "pass"), ("989", "fail"), ("1011", "fail")])
def test_coverage_tolerance_boundary_is_inclusive(itemized, status):
    recs = normalise_receipts(stream_filter(stream(row("C1", amt=itemized)), ["C1"]), "indiv", "2026-11-30")
    c = coverage(_top("C1"), recs, parse_webk(webk_line("C1", 1000, 0).encode())).row(0, named=True)
    assert c["status"] == status, c["pct_gap"]


def test_coverage_implied_unitemized_floors_at_zero_and_itemized_only_gap():
    # itemized persons (700) exceed reported individual contributions (500): implied is 0, not -200
    recs = normalise_receipts(stream_filter(stream(row("C1", amt="700")), ["C1"]), "indiv", "2026-11-30")
    c = coverage(_top("C1"), recs, parse_webk(webk_line("C1", 1000, 500).encode())).row(0, named=True)
    assert c["implied_unitemized"] == 0 and c["unexplained"] == 300
    assert c["pct_gap_itemized_only"] == pytest.approx(0.3)
    # with a real implied term, the itemized-only gap shows what it covered
    c = coverage(_top("C1"), recs, parse_webk(webk_line("C1", 1000, 1000).encode())).row(0, named=True)
    assert c["implied_unitemized"] == 300 and c["status"] == "pass"
    assert c["pct_gap_itemized_only"] == pytest.approx(0.3)


def test_top_spenders_outlier_cutoff_boundary():
    ie = pl.DataFrame({"committee_id": ["A", "B"], "committee_name": ["A", "B"],
                       "amount": [100_000_000.0, 99_999_999.0]})
    # lines of $100M or more are left out; one dollar less is kept
    assert top_spenders(ie, 50)["committee_id"].to_list() == ["B"]


def test_normalise_filings_marks_superseded_for_any_committee():
    # Real shape, C00928374 on 2026-12-04: 1982850 (12P) amended by 2056808; F24s ignored.
    from wpfyr.fec_receipts import normalise_filings, superseded_filings
    rows = [
        {"committee_id": "C1", "file_number": 2056808, "form_type": "F3X", "most_recent": True,
         "amendment_chain": [1982850, 2056808], "coverage_start_date": "2026-04-01T00:00:00",
         "coverage_end_date": "2026-06-03T00:00:00"},
        {"committee_id": "C1", "file_number": 1982850, "form_type": "F3X", "most_recent": False,
         "amendment_chain": [1982850], "coverage_start_date": "2026-04-01", "coverage_end_date": "2026-06-03"},
        {"committee_id": "C1", "file_number": 2027566, "form_type": "F3X", "most_recent": True,
         "amendment_chain": [2027566], "coverage_start_date": "2026-07-01", "coverage_end_date": "2026-09-30"},
        {"committee_id": "C1", "file_number": 1986344, "form_type": "F24", "most_recent": True,
         "amendment_chain": [1986344]},
        {"committee_id": "C1", "file_number": None, "form_type": "FRQ"},
    ]
    f = normalise_filings(rows)
    assert sorted(f["filing_id"].to_list()) == [1982850, 2027566, 2056808]
    assert f.filter(pl.col("filing_id") == 2056808)["coverage_start"].item() == "2026-04-01"
    assert superseded_filings(f).rows() == [("C1", 1982850)]
    assert normalise_filings([]).height == 0 and superseded_filings(normalise_filings([])).height == 0


def test_pull_decision():
    from wpfyr.fec_receipts import pull_decision
    assert pull_decision(None, 10) == (False, "no efile count (404 or empty answer)")
    assert pull_decision(11, 10) == (False, "skipped: 11 efile lines (> 10)")
    assert pull_decision(10, 10) == (True, None)


def test_merge_api_rows_without_transaction_id():
    from wpfyr.fec_receipts import merge_sources, normalise_efile
    bulk = bulk_df([("C1", "T1", 10, 1, 500)])
    rows = [efile_row("C1", None, 10, 500.0), efile_row("C1", None, 30, 70.0, start="2026-04-01", end="2026-04-30")]
    st = {}
    m = merge_sources(bulk, normalise_efile(rows, "2026-12-04"), None, st)
    assert sorted(m["amount"].to_list()) == [70.0, 500.0]
    assert st["api_no_tid_filing_in_bulk"] == 1 and st["api_no_tid_kept"] == 1


def test_amended_bulk_filings_accepts_timestamp_coverage():
    from wpfyr.fec_receipts import amended_bulk_filings, normalise_efile
    bulk = bulk_df([("C1", "T1", 10, 1, 750_000)])
    rows = [efile_row("C1", "T1", 20, 750_000.0, start="2026-01-01T00:00:00", end="2026-03-31T00:00:00")]
    assert amended_bulk_filings(bulk, normalise_efile(rows, "2026-12-04")).rows() == [("C1", 10)]


def test_load_receipts_without_api_file(tmp_path):
    from wpfyr.fec_receipts import RECEIPT_FILES, load_receipts
    b = bulk_df([("C1", "T1", 10, 1, 5), ("C1", "T2", 11, 2, 7)])
    b.write_parquet(tmp_path / RECEIPT_FILES["individual"])
    b.head(0).write_parquet(tmp_path / RECEIPT_FILES["committee"])
    out = load_receipts(tmp_path)
    assert out.height == 2 and set(out["origin"]) == {"bulk"}
    pl.DataFrame({"committee_id": ["C1"], "filing_id": [10]}).write_parquet(tmp_path / RECEIPT_FILES["superseded"])
    assert load_receipts(tmp_path)["amount"].to_list() == [7.0]


class _Resp:
    def __init__(self, body):
        self.body = body
    def read(self):
        return self.body
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


def _api(tmp_path, monkeypatch, answers):
    """FecApi with urlopen replaced by a script of answers (bytes, or an int HTTP code)."""
    import urllib.error
    from wpfyr import fec_api
    monkeypatch.setenv("WPFYR_RAW_DIR", str(tmp_path))
    monkeypatch.setattr(fec_api.time, "sleep", lambda s: None)
    calls = []

    def fake(req, timeout=None):
        calls.append(req.full_url)
        a = answers.pop(0)
        if isinstance(a, int):
            raise urllib.error.HTTPError(req.full_url, a, "x", {}, None)
        return _Resp(a)
    monkeypatch.setattr(fec_api.urllib.request, "urlopen", fake)
    return fec_api.FecApi(key="SECRETKEY", min_interval=0), calls


def test_api_get_retries_429_5xx_and_non_json(tmp_path, monkeypatch):
    api, calls = _api(tmp_path, monkeypatch, [429, 503, b"<html>maintenance</html>", b'{"results": [1]}'])
    assert api.get("/x", {"a": 1}) == {"results": [1]} and len(calls) == 4
    assert api.get("/x", {"a": 1}) == {"results": [1]} and len(calls) == 4  # cached now


def test_api_get_gives_up_and_redacts_key(tmp_path, monkeypatch):
    api, _ = _api(tmp_path, monkeypatch, [500, 500, 500, 500])
    with pytest.raises(RuntimeError) as e:
        api.get("/x")
    assert "SECRETKEY" not in str(e.value) and "REDACTED" in str(e.value)
    api, _ = _api(tmp_path, monkeypatch, [b"nope"] * 4)
    with pytest.raises(RuntimeError, match="non-JSON") as e:
        api.get("/y")
    assert "SECRETKEY" not in str(e.value)


def test_api_get_404_is_empty_and_not_cached(tmp_path, monkeypatch):
    from wpfyr.fec_api import cache_path
    api, calls = _api(tmp_path, monkeypatch, [404, b'{"results": [2]}'])
    assert api.get("/x") == {"results": [], "pagination": {}}
    assert not cache_path("/x", {}).exists()
    assert api.get("/x") == {"results": [2]} and len(calls) == 2


def test_api_get_use_cache_false_refetches_and_does_not_store(tmp_path, monkeypatch):
    from wpfyr.fec_api import cache_path
    api, calls = _api(tmp_path, monkeypatch, [b'{"v": 1}', b'{"v": 2}'])
    assert api.get("/x") == {"v": 1}
    assert api.get("/x", use_cache=False) == {"v": 2} and len(calls) == 2
    assert not cache_path("/x", {}).exists()


def test_api_needs_key(monkeypatch):
    from wpfyr.fec_api import FecApi
    monkeypatch.delenv("FEC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="FEC_API_KEY"):
        FecApi()


def test_superseded_original_kept_when_its_replacement_is_not_in_the_data():
    from wpfyr.fec_receipts import normalise_filings, replaced_in_data, superseded_filings
    f = normalise_filings([
        {"committee_id": "C1", "file_number": 20, "form_type": "F3X", "most_recent": True, "amendment_chain": [10, 20],
         "coverage_start_date": "2026-04-01", "coverage_end_date": "2026-06-30"},
        {"committee_id": "C1", "file_number": 10, "form_type": "F3X", "most_recent": False, "amendment_chain": [10],
         "coverage_start_date": "2026-04-01", "coverage_end_date": "2026-06-30"},
    ])
    sup = superseded_filings(f)
    only_original = pl.DataFrame({"committee_id": ["C1"], "filing_id": [10]})
    drop, kept = replaced_in_data(sup, f, only_original)
    assert drop.height == 0 and kept.rows() == [("C1", 10)]
    both = pl.DataFrame({"committee_id": ["C1", "C1"], "filing_id": [10, 20]})
    drop, kept = replaced_in_data(sup, f, both)
    assert drop.rows() == [("C1", 10)] and kept.height == 0
