import datetime

import polars as pl
import pytest

from wpfyr.fec_masters import WEB_COLUMNS, columns_for, parse_header, parse_pipe, tidy

CM_HEADER = "CMTE_ID,CMTE_NM,CMTE_TP,CAND_ID\n"


def test_parse_header_uppercases_and_strips():
    assert parse_header(" cmte_id, Cmte_Nm ,CAND_ID\n") == ["CMTE_ID", "CMTE_NM", "CAND_ID"]


@pytest.mark.parametrize("text", ["", "A,A", "A,,B", "A,B\nC,D"])
def test_parse_header_rejects_bad(text):
    with pytest.raises(ValueError):
        parse_header(text)


def test_parse_pipe_names_columns_nulls_and_quotes():
    cols = parse_header(CM_HEADER)
    raw = b'C001|ACME "PAC" INC|O|\nC002|CAF\xc9 FUND|V|H0XX00001\n'
    df = parse_pipe(raw, cols)
    assert df.columns == cols
    assert df.shape == (2, 4)
    assert df["CMTE_NM"][0] == 'ACME "PAC" INC'
    assert df["CAND_ID"][0] is None  # empty field -> null
    assert df["CAND_ID"][1] == "H0XX00001"
    assert "�" in df["CMTE_NM"][1]  # bad byte replaced, not fatal


def test_parse_pipe_from_path(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("C001|A|O|\n")
    assert parse_pipe(f, parse_header(CM_HEADER)).height == 1


def test_parse_pipe_rejects_wrong_width():
    with pytest.raises(ValueError):
        parse_pipe(b"C001|A|O|X|EXTRA\n", parse_header(CM_HEADER))
    with pytest.raises(ValueError):
        parse_pipe(b"C001|A|O\n", parse_header(CM_HEADER))


def test_columns_for_web_is_pinned_30():
    assert len(WEB_COLUMNS) == 30 and len(set(WEB_COLUMNS)) == 30
    assert columns_for("weball", None) == WEB_COLUMNS
    assert columns_for("webl", "ignored") == WEB_COLUMNS
    with pytest.raises(ValueError):
        columns_for("cm", None)


def test_tidy_web_types():
    row = ("H2AK01158|PELTOLA, MARY|C|1|DEM|152304.86|0|232791.29|0|83969.49|3483.06|0|0|0|0|0|0|"
           "63252.17|AK|00||||||13500|0|02/13/2026|18521.85|0\n").encode()
    df = tidy("weball", parse_pipe(row, columns_for("weball", None)))
    r = df.row(0, named=True)
    assert r["TTL_RECEIPTS"] == 152304.86 and r["TTL_INDIV_CONTRIB"] == 63252.17
    assert r["OTHER_POL_CMTE_CONTRIB"] == 13500.0
    assert r["CVG_END_DT"] == datetime.date(2026, 2, 13)
    assert r["CAND_OFFICE_DISTRICT"] == "00"  # stays text
    assert r["GEN_ELECTION_PERCENT"] is None
    assert df.schema["CVG_END_DT"] == pl.Date


def test_tidy_leaves_other_tables_as_text():
    df = pl.DataFrame({"A": ["1"]})
    assert tidy("cm", df).equals(df)
