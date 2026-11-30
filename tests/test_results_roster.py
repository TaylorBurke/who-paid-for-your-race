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
