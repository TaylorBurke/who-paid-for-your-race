from datetime import date

import polars as pl
import pytest

from wpfyr.fec_ie import (
    IE_RENAME, EC_RENAME, normalise_ec, normalise_ie, spender_committees, totals_by_office,
)

IE_ROWS = [
    ["H6GA13070", "CLARK, JASMINE", "C1", "PAC ONE", "P", "GA", "13", "H", "DEM", "1,000", "", "1000", "S",
     "Digital", "Meta", "111", "N", "SE.1", "img", "16-MAY-26", "2026", "", "15-MAY-26"],
    ["H6GA13070", "CLARK, JASMINE", "C1", "PAC ONE", "P", "GA", "13", "H", "DEM", "1000", "", "1000", "S",
     "Digital", "Meta", "112", "A1", "SE.1", "img", "17-MAY-26", "2026", "111", "15-MAY-26"],
    ["S8GA00180", "OSSOFF", "C2", "PAC TWO", "G", "GA", "00", "S", "DEM", "(250.50)", "", "0", "O",
     "TV", "Acme", "113", "N", "SE.2", "img", "01-JUN-26", "2026", "", "bad"],
    ["", "", "C2", "PAC TWO", "", "", "", "", "", "9000000000", "", "0", "S", "x", "y", "114", "N", "SE.3", "", "", "", "", ""],
]


def write_csv(path, header, rows):
    q = lambda v: '"' + v + '"'
    path.write_text("\n".join([",".join(header)] + [",".join(q(v) for v in r) for r in rows]) + "\n")


@pytest.fixture
def ie(tmp_path):
    p = tmp_path / "ie.csv"
    write_csv(p, list(IE_RENAME), IE_ROWS)
    return normalise_ie(p, "2026-11-30")


def test_normalise_ie_types_and_fields(ie):
    assert ie.height == 4  # raw rows, nothing deduped
    assert ie["amount"].to_list() == [1000.0, 1000.0, -250.5, 9e9]
    assert ie["dissemination_date"][0] == date(2026, 5, 15)
    assert ie["dissemination_date"][2] is None  # unparseable date becomes null
    assert ie["amendment_ind"].to_list()[:2] == ["N", "A1"]
    assert ie["prev_filing_id"][1] == 111
    assert ie["candidate_id"][3] is None  # blank -> null
    for c in ["filing_form", "report_type", "memo_code", "support_oppose", "candidate_office_state",
              "candidate_office_district", "payee", "purpose", "snapshot_date"]:
        assert c in ie.columns
    assert ie["snapshot_date"][0] == date(2026, 11, 30)


def test_totals_by_office_raw_and_outliers(ie):
    t = {r["candidate_office"]: r for r in totals_by_office(ie).to_dicts()}
    assert t["H"]["rows"] == 2 and t["H"]["total_amount"] == 2000.0
    assert t["S"]["total_amount"] == -250.5
    assert t[None]["rows_outlier"] == 1 and t[None]["total_excl_outliers"] == 0


def test_spender_committees_distinct(ie):
    s = spender_committees(ie)
    assert s["committee_id"].to_list() == ["C1", "C2"]
    assert s.filter(pl.col("committee_id") == "C1")["rows"][0] == 2


def test_missing_columns_raise(tmp_path):
    p = tmp_path / "bad.csv"
    write_csv(p, ["a", "b"], [["1", "2"]])
    with pytest.raises(ValueError):
        normalise_ie(p, "2026-11-30")
    with pytest.raises(ValueError):
        normalise_ec(p, "2026-11-30")


def test_normalise_ec(tmp_path):
    p = tmp_path / "ec.csv"
    row = ["S6IA00314", "X", "S", "IA", "00", "C3", "ALLIANCE", "img", "ASCENT", "1 Main", "DC", "DC",
           "MEDIA", "18-SEP-26", "19-SEP-26", "19-SEP-26", "833.33", "1", "833.33"]
    write_csv(p, list(EC_RENAME), [row])
    ec = normalise_ec(p, "2026-11-30")
    assert ec["reported_amount"][0] == 833.33 and ec["amount"][0] == 833.33 and ec["communication_date"][0] == date(2026, 9, 19)


def test_ec_multi_candidate_amount_is_share(tmp_path):
    p = tmp_path / "ec.csv"
    def row(cand):
        return [cand, "X", "H", "IL", "01", "C3", "ALLIANCE", "img", "ASCENT", "1 Main", "DC", "DC",
                "MEDIA", "18-SEP-26", "19-SEP-26", "19-SEP-26", "29000", "2", "14500"]
    write_csv(p, list(EC_RENAME), [row("H1"), row("H2")])
    ec = normalise_ec(p, "2026-11-30")
    assert ec["reported_amount"].sum() == 58000.0  # double counted
    assert totals_by_office(ec)["total_amount"][0] == 29000.0
