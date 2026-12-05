import copy
import json
import shutil

import polars as pl
import pytest

from wpfyr import contract
from wpfyr.paths import REPO_ROOT

EXAMPLES = REPO_ROOT / "schema" / "examples"


@pytest.fixture
def site(tmp_path):
    """A copy of the examples, as if it were site/data, for mutation tests."""
    d = tmp_path / "data"
    shutil.copytree(EXAMPLES, d)
    return d


def edit(path, fn):
    doc = json.loads(path.read_text())
    fn(doc)
    path.write_text(json.dumps(doc))


def test_examples_pass_and_are_refused_as_site_data():
    assert contract.validate_dir(EXAMPLES, allow_example=True) == []
    errs = contract.validate_dir(EXAMPLES)
    assert errs and all("meta.example" in e for e in errs)


def test_examples_are_current(tmp_path):
    """schema/examples/ must be what scripts/qa/contract_examples.py writes (generated in a temp dir)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("ex", REPO_ROOT / "scripts" / "qa" / "contract_examples.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main(tmp_path)
    fresh = {p.relative_to(tmp_path): p.read_text() for p in tmp_path.rglob("*.json")}
    committed = {p.relative_to(EXAMPLES): p.read_text() for p in EXAMPLES.rglob("*.json")}
    assert fresh == committed, "run scripts/qa/contract_examples.py and commit schema/examples/"


@pytest.mark.parametrize("rel,fn,needle", [
    ("races/ZZ-S2.json", lambda d: d["race"].update(id="ZZ-S1"), "does not match the file name"),
    ("races/ZZ-S2.json", lambda d: d["donors_behind"]["breakdown"]["unexplained"].update(value=0.5), "sums to"),
    ("races/ZZ-S2.json", lambda d: d["spenders"][0]["by_candidate"][0].update(key="x-nobody"), "unknown candidate"),
    ("races/ZZ-S2.json", lambda d: d["spenders"][0]["undisclosed_share"].update(method="other@2"), "not in meta.methods"),
    ("races/ZZ-S2.json", lambda d: d["donors_behind"]["top"][0]["amount"].pop("estimate"), "'estimate' is a required"),
    ("races/ZZ-S2.json", lambda d: d["candidates"][0].update(party_group="Dem"), "is not one of"),
    ("races/ZZ-S2.json", lambda d: d["donors_behind"]["top"][0].update(employer="X"), "Additional properties"),
    ("races/ZZ-S2.json", lambda d: d["donors_behind"]["flow"]["links"][0].update(to="nowhere"), "unknown node"),
    ("races/ZZ-01.json", lambda d: d.update(flags=[]), "disagrees with totals"),
    ("races/ZZ-01.json", lambda d: d["totals"].update(source="nope"), "not in meta.sources"),
    ("states/ZZ.json", lambda d: d["action"].update(primary="not_an_action"), "not in national.json"),
    ("states/ZZ.json", lambda d: d["senate_races"].append("ZZ-S3"), "has no races/ZZ-S3.json"),
    ("zip/999.json", lambda d: d["zips"].update({"12345": [{"st": "ZZ", "d": "01", "share": 1.0}]}), "not under prefix"),
    ("zip/999.json", lambda d: d["zips"]["99901"][0].update(share=0), "less than or equal to the minimum"),
    ("national.json", lambda d: d["headline"][1].pop("method"), "'method' is a required"),
    # review panel 2026-12-04
    ("races/ZZ-S2.json", lambda d: d["candidates"][1].update(key=d["candidates"][0]["key"]), "not unique"),
    ("races/ZZ-03.json", lambda d: d["totals"].update(electioneering=5), "disagrees with totals"),
    ("races/ZZ-S2.json", lambda d: d.update(donors_behind=None), "donors_behind must be null exactly"),
    ("races/ZZ-S2.json", lambda d: d["race"].update(chamber="House"), "disagree with race id"),
    ("races/ZZ-S2.json", lambda d: d["race"].update(seat_class=1), "seat_class 2"),
    ("races/ZZ-01.json", lambda d: d["race"].update(district="02"), "needs district 01"),
    ("races/ZZ-01.json", lambda d: d["race"].update(at_large=True), "at_large"),
    ("races/ZZ-S2.json", lambda d: d["donors_behind"]["top"][4]["amount"].update(value=9_999), "floor"),
    ("races/ZZ-S2.json", lambda d: d.update(flags=[]), "estimate_incomplete flag disagrees"),
    ("states/ZZ.json", lambda d: d.update(senate_races=["ZZ-01"]), "not a ZZ Senate race"),
    ("states/ZZ.json", lambda d: d["districts"][0].update(district="02"), "has race id ZZ-01"),
    ("states/XX.json", lambda d: d.update(senate_races=["XX-S1"]), "voting_members is false"),
    ("zip/999.json", lambda d: d["zips"]["99902"].reverse(), "not sorted"),
    ("zip/999.json", lambda d: d["zips"]["99902"][0].update(share=0.9), "shares sum"),
    ("zip/999.json", lambda d: d["zips"]["99904"][0].update(d="00"), "must use district 98"),
    ("zip/999.json", lambda d: d["zips"]["99905"][0].update(d="00"), "territory entries use district 98"),
    ("zip/999.json", lambda d: d["zips"]["99901"][0].update(d="07"), "ZZ-07, which has no race file"),
    ("zip/999.json", lambda d: d["zips"]["99901"][0].update(st="QQ"), "QQ, which has no state file"),
    ("national.json", lambda d: d["actions"]["organizations"][0].update(volunteer_url="javascript:alert(1)"),
     "does not match"),
    ("national.json", lambda d: d["meta"]["methods"]["pro_rata_receipts@1.0"].update(methodology_url="javascript:x"),
     "does not match"),
    ("national.json", lambda d: d["meta"].update(generated_at="yesterday"), "does not match"),
    ("national.json", lambda d: d.update(states=[s for s in d["states"] if s["st"] != "YY"]), "not listed in national"),
])
def test_contract_catches(site, rel, fn, needle):
    edit(site / rel, fn)
    errs = contract.validate_dir(site, allow_example=True)
    assert any(needle in e for e in errs), errs


def test_coordinated_only_race_is_valid_without_estimate(site):
    """Party coordinated money alone: not 'no outside spending', but no donor estimate either."""
    edit(site / "races/ZZ-03.json",
         lambda d: (d["totals"].update(party_coordinated=5), d["flags"].remove("no_outside_spending")))
    assert [e for e in contract.validate_dir(site, allow_example=True) if "ZZ-03" in e] == []


@pytest.mark.parametrize("delta,ok", [(0.009, True), (-0.009, True), (0.011, False), (-0.011, False)])
def test_breakdown_sum_tolerance(site, delta, ok):
    edit(site / "races/ZZ-S2.json",
         lambda d: d["donors_behind"]["breakdown"]["itemized_donors"].update(value=round(0.62 + delta, 3)))
    errs = [e for e in contract.validate_dir(site, allow_example=True) if "sums to" in e]
    assert (errs == []) == ok, errs


@pytest.mark.parametrize("rel,new", [("zip/999.json", "zip/998.json"), ("states/ZZ.json", "states/ZY.json")])
def test_file_name_must_match_contents(site, rel, new):
    (site / rel).rename(site / new)
    assert any("does not match the file name" in e for e in contract.validate_dir(site, allow_example=True))


def test_main_exit_codes(site, tmp_path, capsys):
    assert contract.main([str(tmp_path / "missing")]) == 0
    assert "does not exist yet" in capsys.readouterr().out
    assert contract.main([str(site)]) == 1  # the examples carry meta.example
    assert "problem(s)" in capsys.readouterr().out
    for p in site.rglob("*.json"):
        edit(p, lambda d: d["meta"].pop("example"))
    assert contract.main([str(site)]) == 0


def test_budget_is_enforced(site, monkeypatch):
    monkeypatch.setitem(contract.BUDGETS, "race", 500)
    errs = contract.validate_dir(site, allow_example=True)
    assert any("ZZ-S2.json" in e and "over the 500 budget" in e for e in errs)


def test_unknown_files_are_reported(site):
    (site / "extra.json").write_text("{}")
    assert any("not a contract file" in e for e in contract.validate_dir(site, allow_example=True))


def test_real_zip_shards_fit_schema_and_budget(tmp_path):
    """Shards built from the committed crosswalk, in the contract's shape, stay valid and small.
    Replace with the real shard builder's output once #19 lands."""
    src = REPO_ROOT / "data" / "processed" / "zip_district.csv"
    if not src.exists():
        pytest.skip("zip_district.csv not present")
    z = (pl.read_csv(src, infer_schema_length=0)
         .with_columns(pl.col("pop_share").cast(pl.Float64), pl.col("zip").str.slice(0, 3).alias("prefix"))
         .sort(["zip", "pop_share"], descending=[False, True]))
    meta = json.loads((EXAMPLES / "zip" / "999.json").read_text())["meta"]
    meta.pop("example")
    territories = {"PR", "GU", "VI", "AS", "MP"}
    out = tmp_path / "zip"
    out.mkdir()
    for (prefix,), g in z.group_by("prefix"):
        zips: dict = {}
        for r in g.iter_rows(named=True):
            e = {"st": r["state"], "d": r["district"], "share": max(round(r["pop_share"], 3), 0.001)}
            if r["state"] in territories:
                e["territory"] = True
            zips.setdefault(r["zip"], []).append(e)
        (out / f"{prefix}.json").write_text(json.dumps({"meta": meta, "prefix": prefix, "zips": zips},
                                                       separators=(",", ":")))
    assert contract.validate_dir(tmp_path) == []
    biggest = max(contract.gz_size(p) for p in out.glob("*.json"))
    assert biggest < contract.BUDGETS["zip"] / 10
