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


def test_normalise_efile_and_merge_sources():
    from wpfyr.fec_receipts import merge_sources, normalise_efile
    bulk = normalise_receipts(stream_filter(stream(
        row("C1", amt="100").replace("|2026X|", "|2026X|", 1),
    ), ["C1"]), "indiv", "2026-11-30").with_columns(
        pl.Series("transaction_id", ["T1"]), pl.Series("filing_id", [5], dtype=pl.Int64))
    api_rows = [
        {"committee_id": "C1", "transaction_id": "T1", "file_number": 5, "contribution_receipt_amount": 100.0,
         "contribution_receipt_date": "2026-03-15", "entity_type": "IND", "contributor_name": "DOE, JANE"},
        {"committee_id": "C1", "transaction_id": "T2", "file_number": 6, "contribution_receipt_amount": 900.0,
         "contribution_receipt_date": "2026-10-01T00:00:00", "entity_type": "PAC", "memo_code": "", "line_number": "SA11AI"},
        {"committee_id": "C1", "transaction_id": "T1", "file_number": 7, "contribution_receipt_amount": 120.0,
         "contribution_receipt_date": "2026-03-15", "entity_type": "IND", "amendment_indicator": "A"},
    ]
    extra = normalise_efile(api_rows, "2026-11-30")
    assert extra["origin"].unique().to_list() == ["api_efile"] and extra["transaction_date"][1] == date(2026, 10, 1)
    m = merge_sources(bulk, extra).sort("transaction_id", "filing_id")
    # same filing as bulk dropped; the amendment (filing 7) supersedes bulk filing 5; T2 is new
    assert m["transaction_id"].to_list() == ["T1", "T2"]
    assert m["amount"].to_list() == [120.0, 900.0] and m["origin"].to_list() == ["api_efile", "api_efile"]
    only_dup = merge_sources(bulk, extra.head(1))
    assert only_dup["origin"].to_list() == ["bulk"]
    assert normalise_efile([], "2026-11-30").is_empty()
    assert __import__("wpfyr.fec_api", fromlist=["x"]).redact("u?api_key=SECRET&a=1") == "u?api_key=REDACTED&a=1"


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
