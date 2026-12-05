"""Check the page's data files against the contract (docs/data-contract.md, schema/*.json).

    python -m wpfyr.contract [site/data]        # from scripts/, or via `make validate`

Checks each file against its JSON Schema, its gzipped size against the budget, and the
cross-file rules a schema cannot express (ids that must exist, file names that must match).
Returns a list of problems; empty means the directory passes.
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import best_match
from referencing import Registry, Resource

from wpfyr.paths import REPO_ROOT

SCHEMA_DIR = REPO_ROOT / "schema"
# Gzipped byte budgets per file kind (ticket #14). States share the race budget.
BUDGETS = {"national": 50_000, "state": 20_000, "race": 20_000, "zip": 30_000}
DONOR_FLOOR = 10_000          # named donors need an estimated $10k+ behind the race (owner, 2026-12-04)
INCOMPLETE_ABOVE = 0.10       # estimate_incomplete when unexplained + not_analysed exceed this
NO_VOTING_MEMBER = "98"       # Census district code for DC and the territories
SCHEMAS = {"national": "national.schema.json", "state": "state.schema.json",
           "race": "race.schema.json", "zip": "zip.schema.json"}


def _registry() -> Registry:
    resources = []
    for p in sorted(SCHEMA_DIR.glob("*.schema.json")):
        doc = json.loads(p.read_text())
        resources.append((doc["$id"], Resource.from_contents(doc)))
    return Registry().with_resources(resources)


def validators() -> dict[str, Draft202012Validator]:
    reg = _registry()
    out = {}
    for kind, name in SCHEMAS.items():
        schema = json.loads((SCHEMA_DIR / name).read_text())
        out[kind] = Draft202012Validator(schema, registry=reg, format_checker=FormatChecker())
    return out


def kind_of(rel: Path) -> str | None:
    if rel.as_posix() == "national.json":
        return "national"
    top = rel.parts[0] if len(rel.parts) == 2 else None
    return {"states": "state", "races": "race", "zip": "zip"}.get(top)


def gz_size(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), 9))


def _walk_refs(obj, key: str):
    """Yield every value stored under `key` anywhere in obj."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from _walk_refs(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_refs(v, key)


def _meta_checks(name: str, doc: dict, allow_example: bool) -> list[str]:
    errs = []
    meta = doc.get("meta", {})
    if meta.get("example") and not allow_example:
        errs.append(f"{name}: meta.example is set; synthetic files must not ship in site/data")
    sources = {s["id"] for s in meta.get("sources", [])}
    methods = set(meta.get("methods", {}))
    body = {k: v for k, v in doc.items() if k != "meta"}
    for key in ("source", "results_source", "us_adults_source"):
        for ref in _walk_refs(body, key):
            if isinstance(ref, str) and ref not in sources:
                errs.append(f"{name}: {key} '{ref}' is not in meta.sources")
    for ref in _walk_refs(body, "method"):
        if isinstance(ref, str) and ref not in methods:
            errs.append(f"{name}: method '{ref}' is not in meta.methods")
    return errs


def race_id_parts(rid: str) -> tuple[str, str, str]:
    """'OK-01' -> ('OK', 'House', '01'); 'OH-S3' -> ('OH', 'Senate', '3')."""
    st, rest = rid.split("-", 1)
    return (st, "Senate", rest[1:]) if rest.startswith("S") else (st, "House", rest)


def _race_checks(name: str, stem: str, doc: dict) -> list[str]:
    errs = []
    race = doc["race"]
    if race["id"] != stem:
        errs.append(f"{name}: race.id {race['id']} does not match the file name")
    st, chamber, rest = race_id_parts(race["id"])
    if race["st"] != st or race["chamber"] != chamber:
        errs.append(f"{name}: st/chamber {race['st']}/{race['chamber']} disagree with race id {race['id']}")
    if chamber == "House" and (race["district"] != rest or race["seat_class"] is not None):
        errs.append(f"{name}: a House race needs district {rest} and seat_class null")
    if chamber == "Senate" and (race["district"] is not None or str(race["seat_class"]) != rest):
        errs.append(f"{name}: a Senate race needs district null and seat_class {rest}")
    if race["at_large"] != (race["district"] == "00"):
        errs.append(f"{name}: at_large must be true exactly for district 00")
    keys = [c["key"] for c in doc["candidates"]]
    if len(keys) != len(set(keys)):
        errs.append(f"{name}: candidate keys are not unique")
    for s in doc["spenders"]:
        for b in s["by_candidate"]:
            if b["key"] not in keys:
                errs.append(f"{name}: spender {s['committee_id']} refers to unknown candidate {b['key']}")
    db = doc["donors_behind"]
    if db is not None:
        total = sum(v["value"] for v in db["breakdown"].values())
        if abs(total - 1) > 0.01:
            errs.append(f"{name}: donors_behind.breakdown sums to {total:.3f}, not 1")
        ids = {n["id"] for n in db["flow"]["nodes"]}
        for link in db["flow"]["links"]:
            if link["from"] not in ids or link["to"] not in ids:
                errs.append(f"{name}: flow link {link['from']}->{link['to']} uses an unknown node")
        for d in db["top"]:
            if d["amount"]["value"] < DONOR_FLOOR:
                errs.append(f"{name}: named donor under the ${DONOR_FLOOR:,} floor")
        gap = db["breakdown"]["unexplained"]["value"] + db["breakdown"]["not_analysed"]["value"]
        if (gap > INCOMPLETE_ABOVE) != ("estimate_incomplete" in doc["flags"]):
            errs.append(f"{name}: estimate_incomplete flag disagrees with the breakdown "
                        f"(unexplained + not_analysed = {gap:.2f})")
    elif "estimate_incomplete" in doc["flags"]:
        errs.append(f"{name}: estimate_incomplete set without donors_behind")
    t = doc["totals"]
    has_money = any(t[k] for k in ("independent_expenditures", "electioneering", "party_coordinated"))
    if has_money == ("no_outside_spending" in doc["flags"]):
        errs.append(f"{name}: no_outside_spending flag disagrees with totals")
    has_base = bool(t["independent_expenditures"] or t["electioneering"])
    if has_base != (db is not None):
        errs.append(f"{name}: donors_behind must be null exactly when independent expenditures and "
                    "electioneering are both zero")
    return errs


def _zip_checks(name: str, stem: str, doc: dict) -> list[str]:
    errs = []
    if doc["prefix"] != stem:
        errs.append(f"{name}: prefix {doc['prefix']} does not match the file name")
    for z, entries in doc["zips"].items():
        if not z.startswith(doc["prefix"]):
            errs.append(f"{name}: ZIP {z} is not under prefix {doc['prefix']}")
        shares = [e["share"] for e in entries]
        if shares != sorted(shares, reverse=True):
            errs.append(f"{name}: ZIP {z} districts are not sorted by share, largest first")
        if abs(sum(shares) - 1) > 0.02:
            errs.append(f"{name}: ZIP {z} shares sum to {sum(shares):.3f}, not 1")
        for e in entries:
            if e.get("territory") and e["d"] != NO_VOTING_MEMBER:
                errs.append(f"{name}: ZIP {z}: territory entries use district {NO_VOTING_MEMBER}")
    return errs


def _describe(name: str, e) -> str:
    """One line per schema error. For anyOf/oneOf (nullable objects) show the most relevant
    inner error instead of "is not valid under any of the given schemas"."""
    while e.context:
        branches = [c for c in e.context if not (c.validator == "type" and c.validator_value == "null")]
        e = best_match(branches or e.context)
    return f"{name}: {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"


def validate_dir(root: str | Path, allow_example: bool = False) -> list[str]:
    root = Path(root)
    vals = validators()
    errs: list[str] = []
    docs: dict[str, dict[str, dict]] = {k: {} for k in SCHEMAS}
    present: dict[str, set[str]] = {k: set() for k in SCHEMAS}  # files found, valid or not
    for path in sorted(root.rglob("*.json")):
        rel = path.relative_to(root)
        kind = kind_of(rel)
        name = rel.as_posix()
        if kind is None:
            errs.append(f"{name}: not a contract file (expected national.json, states/, races/ or zip/)")
            continue
        try:
            doc = json.loads(path.read_text())
        except json.JSONDecodeError as e:
            errs.append(f"{name}: invalid JSON: {e}")
            continue
        present[kind].add(path.stem)
        schema_errs = sorted(vals[kind].iter_errors(doc), key=lambda e: list(e.absolute_path))
        errs += [_describe(name, e) for e in schema_errs[:20]]
        size = gz_size(path)
        if size > BUDGETS[kind]:
            errs.append(f"{name}: {size} bytes gzipped, over the {BUDGETS[kind]} budget")
        if schema_errs:
            continue
        errs += _meta_checks(name, doc, allow_example)
        if kind == "race":
            errs += _race_checks(name, path.stem, doc)
        elif kind == "zip":
            errs += _zip_checks(name, path.stem, doc)
        elif kind == "state" and doc["st"] != path.stem:
            errs.append(f"{name}: st {doc['st']} does not match the file name")
        docs[kind][path.stem] = doc

    # Cross-file references.
    nat = docs["national"].get("national")
    library = set(nat["actions"]["library"]) if nat else set()
    for st, doc in docs["state"].items():
        for rid in doc["senate_races"] + [d["race_id"] for d in doc["districts"]]:
            if rid not in present["race"]:
                errs.append(f"states/{st}.json: race {rid} has no races/{rid}.json")
        for rid in doc["senate_races"]:
            if race_id_parts(rid)[:2] != (st, "Senate"):
                errs.append(f"states/{st}.json: senate_races has {rid}, not a {st} Senate race")
        for d in doc["districts"]:
            if race_id_parts(d["race_id"]) != (st, "House", d["district"]):
                errs.append(f"states/{st}.json: district {d['district']} has race id {d['race_id']}")
        if not doc["voting_members"] and (doc["senators"] or doc["senate_races"] or doc["districts"]):
            errs.append(f"states/{st}.json: voting_members is false but it lists members or races")
    # Every ZIP must resolve: to a race file for a voting state, to 98 for one without members.
    if docs["state"]:
        for prefix, zdoc in docs["zip"].items():
            for z, entries in zdoc["zips"].items():
                for e in entries:
                    sdoc = docs["state"].get(e["st"])
                    if e.get("territory"):
                        continue
                    if sdoc is None:
                        errs.append(f"zip/{prefix}.json: ZIP {z} points at {e['st']}, which has no state file")
                    elif not sdoc["voting_members"]:
                        if e["d"] != NO_VOTING_MEMBER:
                            errs.append(f"zip/{prefix}.json: ZIP {z} in {e['st']} (no voting member) "
                                        f"must use district {NO_VOTING_MEMBER}")
                    elif f"{e['st']}-{e['d']}" not in present["race"]:
                        errs.append(f"zip/{prefix}.json: ZIP {z} points at {e['st']}-{e['d']}, which has no race file")
        if nat:
            for a in [doc["action"]["primary"], *doc["action"]["secondary"]]:
                if a not in library:
                    errs.append(f"states/{st}.json: action '{a}' is not in national.json actions.library")
    if nat:
        listed = {s["st"] for s in nat["states"]}
        errs += [f"states/{st}.json: state not listed in national.json states" for st in docs["state"] if st not in listed]
    return errs


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    root = Path(argv[0]) if argv else REPO_ROOT / "site" / "data"
    if not root.exists():
        print(f"contract: {root} does not exist yet; nothing to check")
        return 0
    errs = validate_dir(root)
    for e in errs:
        print(e)
    print(f"contract: {len(errs)} problem(s) in {root}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
