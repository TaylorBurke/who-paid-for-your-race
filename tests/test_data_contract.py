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


def test_examples_are_current():
    """schema/examples/ must be what scripts/qa/contract_examples.py writes."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("ex", REPO_ROOT / "scripts" / "qa" / "contract_examples.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    before = {p: p.read_text() for p in EXAMPLES.rglob("*.json")}
    mod.main()
    assert {p: p.read_text() for p in EXAMPLES.rglob("*.json")} == before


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
])
def test_contract_catches(site, rel, fn, needle):
    edit(site / rel, fn)
    errs = contract.validate_dir(site, allow_example=True)
    assert any(needle in e for e in errs), errs


def test_budget_is_enforced(site, monkeypatch):
    monkeypatch.setitem(contract.BUDGETS, "race", 500)
    errs = contract.validate_dir(site, allow_example=True)
    assert any("ZZ-S2.json" in e and "over the 500 budget" in e for e in errs)


def test_unknown_files_are_reported(site):
    (site / "extra.json").write_text("{}")
    assert any("not a contract file" in e for e in contract.validate_dir(site, allow_example=True))


def test_real_zip_shards_fit_schema_and_budget(tmp_path):
    """Shards built from the committed crosswalk, in the contract's shape, stay valid and small."""
    z = (pl.read_csv(REPO_ROOT / "data" / "processed" / "zip_district.csv", infer_schema_length=0)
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
