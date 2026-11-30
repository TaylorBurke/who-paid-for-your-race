import copy

from wpfyr import validate_results as v
from wpfyr.wikitext_results import parse_candidates

RESULTS = v.read(v.MANUAL / "results_2026.csv")
ROSTER = v.read(v.MANUAL / "roster_120th.csv")


def test_committed_roster_is_valid():
    assert v.validate_roster(ROSTER) == []


def test_committed_results_are_valid():
    assert v.validate_results(RESULTS) == []
    assert v.cross_check(RESULTS, ROSTER) == []


def test_counts_and_at_large():
    house = [r for r in ROSTER if r["chamber"] == "House"]
    senate = [r for r in ROSTER if r["chamber"] == "Senate"]
    assert len(house) == 435 and len(senate) == 100
    for st in v.AT_LARGE:
        assert [r["district"] for r in house if r["state"] == st] == ["00"]


def test_validator_catches_problems():
    bad = copy.deepcopy(ROSTER)
    bad = [r for r in bad if not (r["chamber"] == "Senate" and r["state"] == "AL")][:]
    assert any("AL" in e for e in v.validate_roster(bad))
    bad = copy.deepcopy(ROSTER)
    next(r for r in bad if r["state"] == "WY" and r["chamber"] == "House")["district"] = "01"
    assert any("at-large" in e for e in v.validate_roster(bad))


def test_unresolved_races_never_name_a_winner():
    bad = copy.deepcopy(RESULTS)
    row = next(r for r in bad if r["status"] == "runoff")
    row["winner"] = "Y"
    assert v.validate_results(bad)


def test_parser_marks_winner_only_from_source_and_no_guess():
    block = (
        "*{{Party stripe|Republican Party (US)}}{{aye}} '''[[A B]]''' (Republican) 55.0%\n"
        "*{{Party stripe|Democratic Party (US)}}C D (Democratic){{efn|note}} 44.0%\n"
    )
    cands, _ = parse_candidates(block)
    assert [c["winner"] for c in cands] == [True, False]
    cands, _ = parse_candidates(block.replace("{{aye}} '''[[A B]]'''", "[[A B]]"))
    assert not any(c["winner"] for c in cands)


def _leg(state, cls, last):
    return {"type": "sen", "state": state, "senate_class": cls, "full_name": f"A {last}",
            "last_name": last, "first_name": "A", "nickname": "", "party": "Democrat",
            "bioguide_id": f"B{last}", "fec_ids": ""}


def _sen_rows(status, winner):
    return [
        {"office": "Senate", "state": "ZZ", "district": "", "candidate_name": "X One", "party": "Democratic",
         "votes": "", "vote_pct": "", "winner": winner, "status": status, "source_url": "u", "as_of": "d"},
        {"office": "Senate", "state": "ZZ", "district": "", "candidate_name": "Y Two", "party": "Republican",
         "votes": "", "vote_pct": "", "winner": "N" if winner == "Y" else winner, "status": status,
         "source_url": "u", "as_of": "d"},
    ]


def test_uncalled_senate_race_keeps_the_seat_as_placeholder():
    from importlib import import_module
    mod = import_module("gather.results_2026")
    legs = [_leg("ZZ", "2", "Old"), _leg("ZZ", "1", "Other")]
    for status in ("uncalled", "runoff"):
        rows = [r for r in mod.build_roster(_sen_rows(status, "uncalled"), legs) if r["chamber"] == "Senate"]
        assert len(rows) == 2
        blank = [r for r in rows if not r["name"]]
        assert len(blank) == 1 and blank[0]["status"] == status
    rows = [r for r in mod.build_roster(_sen_rows("called", "Y"), legs) if r["chamber"] == "Senate"]
    assert sorted(r["name"] for r in rows) == ["A Other", "X One"]


def test_instant_runoff_text_in_a_ref_does_not_wipe_candidates():
    block = (
        "*{{Party stripe|Republican Party (US)}}{{aye}} '''[[A B]]''' (Republican) 55.0%<ref>Instant runoff tabulation</ref>\n"
        "*{{Party stripe|Democratic Party (US)}}C D (Democratic) 44.0%\n"
    )
    cands, stage = parse_candidates(block)
    assert len(cands) == 2 and stage == "final"


def test_real_runoff_and_irv_headers_still_work():
    irv = (
        "{{collapsible list|title= {{small|First round:}}\n"
        "| {{Party stripe|Republican Party (US)}}{{mby}} [[A B]] (Republican) 47.5%\n"
        "| {{Party stripe|Independent}}{{mby}} C D (Independent) 41.8%}}\n"
        "* '''{{small|[[Instant-runoff voting|Instant runoff]]:}}'''\n"
        "* {{Party stripe|Republican Party (US)}}{{aye}} '''[[A B]]''' (Republican) 51.4%\n"
        "*{{Party stripe|Independent}}C D (Independent) 48.6%\n"
    )
    cands, _ = parse_candidates(irv)
    assert [c["pct"] for c in cands] == ["51.4", "48.6"] and cands[0]["winner"]
    runoff = (
        "{{collapsible list|title={{small|General election:}}\n"
        "|{{Party stripe|Democratic Party (US)}}{{mby}} P M (Democratic) 17.9%\n"
        "|{{Party stripe|Republican Party (US)}}{{mby}} G F (Republican) 17.2%}}\n"
        "*{{small|'''Runoff:'''}}\n"
        "*{{Party stripe|Republican Party (US)}}G F (Republican)\n"
    )
    cands, stage = parse_candidates(runoff)
    assert stage == "runoff_pending" and not any(c["winner"] for c in cands)
