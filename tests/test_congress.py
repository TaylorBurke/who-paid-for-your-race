import csv
import json

import pytest

from wpfyr import congress as cg
from wpfyr.provenance import load_manifest, record

BILLS = [
    {"id": "hjres1-119", "group": "amendment", "sponsor_bioguide_id": "A1", "url": "https://x/hjres1"},
    {"id": "s2-119", "group": "disclose", "sponsor_bioguide_id": "B1", "url": "https://x/s2"},
]
COS = {
    "hjres1-119": [
        {"bioguide_id": "C1", "withdrawn_date": ""},
        {"bioguide_id": "D1", "withdrawn_date": "2026-01-02"},
    ],
    "s2-119": [{"bioguide_id": "A1", "withdrawn_date": ""}],
}
MEMBERS = [
    {"bioguide_id": "A1", "name": "Adams, Ann", "chamber": "House", "state": "MA", "district": "02", "party": "Democratic"},
    {"bioguide_id": "Z9", "name": "Zed, Zack", "chamber": "House", "state": "TX", "district": "09", "party": "Republican"},
    {"bioguide_id": "R7", "name": "Rowe, Rita", "chamber": "House", "state": "OH", "district": "01", "party": "Republican"},
]


def row(name, bg="", state="MA", district="02", chamber="House"):
    return {"name": name, "bioguide_id": bg, "state": state, "district": district, "chamber": chamber,
            "party": "Democratic"}


def test_redact_and_public_url_never_carry_key():
    assert "SECRET" not in cg.redact("https://a/b?api_key=SECRET&x=1")
    u = cg.public_url("bill/119/hr/1", {"api_key": "SECRET", "limit": 5})
    assert "api_key" not in u and "limit=5" in u


def test_record_refuses_key_url(tmp_path, monkeypatch):
    monkeypatch.setenv("WPFYR_RAW_DIR", str(tmp_path / "raw"))
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "f.json").write_text("{}")
    with pytest.raises(ValueError):
        record("https://a?api_key=SECRET", "f.json", license="pd", manifest_path=tmp_path / "m.json")


def test_client_caches_and_records_without_key(tmp_path, monkeypatch):
    monkeypatch.setenv("WPFYR_RAW_DIR", str(tmp_path / "raw"))
    urls = []

    def fetch(url):
        urls.append(url)
        return json.dumps({"items": [{"a": 1}], "pagination": {"count": 1}}).encode()

    mp = tmp_path / "manifest.json"
    c = cg.Client(fetch=fetch, manifest_path=mp)
    assert c.get_all("bill/119/hr/1/cosponsors", "items") == [{"a": 1}]
    assert c.get_all("bill/119/hr/1/cosponsors", "items") == [{"a": 1}]
    assert len(urls) == 1  # second call served from cache
    files = load_manifest(mp)["files"]
    assert len(files) == 1
    assert "api_key" not in json.dumps(files)


def test_normalize_member_and_cosponsor():
    m = cg.normalize_member({"bioguideId": "X1", "name": "Doe, Jane", "partyName": "Republican",
                             "state": "New Hampshire", "district": 1,
                             "terms": {"item": [{"chamber": "House of Representatives"}]}})
    assert (m["state"], m["district"], m["chamber"], m["party"]) == ("NH", "01", "House", "Republican")
    s = cg.normalize_member({"bioguideId": "X2", "name": "Roe, Al", "partyName": "Democratic", "state": "Ohio",
                             "district": None, "terms": {"item": [{"chamber": "Senate"}]}})
    assert (s["chamber"], s["district"]) == ("Senate", "")
    c = cg.normalize_cosponsors([{"bioguideId": "C1", "fullName": "Rep. C", "party": "D", "state": "MA",
                                  "district": 3, "sponsorshipDate": "2026-01-01", "isOriginalCosponsor": True,
                                  "sponsorshipWithdrawnDate": "2026-02-01"}])[0]
    assert c["district"] == "3" and c["withdrawn_date"] == "2026-02-01" and c["original_cosponsor"]


def test_recorded_votes():
    acts = [{"actionDate": "2026-05-01", "text": "Passed",
             "recordedVotes": [{"chamber": "House", "rollNumber": 12, "url": "u", "date": "2026-05-01"}]},
            {"actionDate": "2026-05-02", "text": "No vote"}]
    v = cg.recorded_votes(acts)
    assert len(v) == 1 and v[0]["roll_number"] == 12


def test_match_119th_requires_unique_same_district_surname():
    assert cg.match_119th(row("Ann Adams"), MEMBERS) == "A1"
    assert cg.match_119th(row("Ann Adams", district="03"), MEMBERS) == ""
    assert cg.match_119th(row("Bob Adams", state="TX"), MEMBERS) == ""
    assert cg.match_119th(row("Ann Adams Jr."), MEMBERS) == "A1"
    assert cg.match_119th(row(""), MEMBERS) == ""


def test_compute_positions_statuses():
    roster = [row("Ann Adams", "A1"), row("Cy Cole", "C1", "NY", "05"), row("Dee Dunn", "D1", "NY", "06"),
              row("Eve Eden", "E1", "NY", "07"), row("New Person", "", "CA", "01")]
    out = {r["name"]: r for r in cg.compute_positions(roster, MEMBERS, BILLS, COS)}
    a = out["Ann Adams"]  # sponsor of the amendment, cosponsor of disclose
    assert (a["amendment"], a["disclose"]) == ("sponsor", "cosponsor")
    assert a["bill_ids"] == "hjres1-119;s2-119"
    assert a["source_urls"] == "https://x/hjres1;https://x/s2"
    assert (out["Cy Cole"]["amendment"], out["Cy Cole"]["disclose"]) == ("cosponsor", "no_record")
    d = out["Dee Dunn"]  # withdrawn cosponsor counts as no_record but is kept
    assert d["amendment"] == "no_record" and d["withdrawn_bill_ids"] == "hjres1-119" and d["bill_ids"] == ""
    assert out["Eve Eden"]["amendment"] == "no_record"
    n = out["New Person"]
    assert n["amendment"] == n["disclose"] == "not_in_119th" and n["bioguide_id"] == ""
    # current 119th members absent from the roster still get a row
    assert out["Zed, Zack"]["in_roster_120th"] == "N" and out["Zed, Zack"]["amendment"] == "no_record"
    assert out["Ann Adams"]["in_roster_120th"] == "Y"


def test_write_csv_columns(tmp_path):
    p = tmp_path / "o.csv"
    cg.write_csv(p, [{"bioguide_id": "A1", "name": "n", "extra": 1}], cg.POSITION_COLUMNS)
    r = next(csv.DictReader(open(p)))
    assert list(r)[:6] == ["bioguide_id", "name", "chamber", "state", "district", "party"]
