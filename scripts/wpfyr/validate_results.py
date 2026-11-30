"""Validate data/manual/results_2026.csv and data/manual/roster_120th.csv.

Run: uv run python -m wpfyr.validate_results   (from scripts/) or via `make test`.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

from .paths import REPO_ROOT

MANUAL = REPO_ROOT / "data" / "manual"
AT_LARGE = {"AK", "DE", "ND", "SD", "VT", "WY"}
STATES = set(
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()
)
HOUSE_SEATS = {  # 2020 apportionment, unchanged for 2026 (redistricting moves lines, not seat counts)
    "AL": 7, "AK": 1, "AZ": 9, "AR": 4, "CA": 52, "CO": 8, "CT": 5, "DE": 1, "FL": 28, "GA": 14,
    "HI": 2, "ID": 2, "IL": 17, "IN": 9, "IA": 4, "KS": 4, "KY": 6, "LA": 6, "ME": 2, "MD": 8,
    "MA": 9, "MI": 13, "MN": 8, "MS": 4, "MO": 8, "MT": 2, "NE": 3, "NV": 4, "NH": 2, "NJ": 12,
    "NM": 3, "NY": 26, "NC": 14, "ND": 1, "OH": 15, "OK": 5, "OR": 6, "PA": 17, "RI": 2, "SC": 7,
    "SD": 1, "TN": 9, "TX": 38, "UT": 4, "VT": 1, "VA": 11, "WA": 10, "WV": 2, "WI": 8, "WY": 1,
}


def read(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def validate_roster(rows: list[dict]) -> list[str]:
    errs: list[str] = []
    house = [r for r in rows if r["chamber"] == "House"]
    senate = [r for r in rows if r["chamber"] == "Senate"]
    if len(house) != 435:
        errs.append(f"expected 435 House rows, got {len(house)}")
    if len(senate) != 100:
        errs.append(f"expected 100 Senate rows, got {len(senate)}")
    per_state = Counter(r["state"] for r in senate)
    for st in sorted(STATES):
        if per_state.get(st, 0) != 2:
            errs.append(f"{st}: {per_state.get(st, 0)} senators, expected 2")
    seats = Counter(r["state"] for r in house)
    seen = set()
    for r in house:
        st, d = r["state"], r["district"]
        if st in AT_LARGE and d != "00":
            errs.append(f"{st} is at-large; district must be 00, got {d!r}")
        if st not in AT_LARGE and (not d.isdigit() or not 1 <= int(d) <= HOUSE_SEATS.get(st, 0)):
            errs.append(f"{st}-{d}: district out of range")
        if (st, d) in seen:
            errs.append(f"duplicate House seat {st}-{d}")
        seen.add((st, d))
    for st, n in HOUSE_SEATS.items():
        if seats.get(st, 0) != n:
            errs.append(f"{st}: {seats.get(st, 0)} House seats, expected {n}")
    for r in rows:
        if r["status"] in ("elected",) or r["status"].startswith("holdover"):
            if not r["name"] or not r["party"]:
                errs.append(f"{r['chamber']} {r['state']}-{r['district']}: missing name/party")
        elif not r["name"] and r["status"] not in ("runoff", "uncalled", "vacant"):
            errs.append(f"{r['state']}-{r['district']}: blank seat needs an explicit status")
    return errs


def validate_results(rows: list[dict]) -> list[str]:
    errs: list[str] = []
    races: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        races[(r["office"].split("-")[0], r["state"], r["district"], r["office"])].append(r)
    houses = [k for k in races if k[0] == "House"]
    senates = [k for k in races if k[0] == "Senate"]
    if len(houses) != 435:
        errs.append(f"expected 435 House races, got {len(houses)}")
    if len(senates) != 35:
        errs.append(f"expected 35 Senate races (33 regular + 2 special), got {len(senates)}")
    for k, cs in races.items():
        label = "-".join(x for x in k[1:3] if x) + f" ({k[3]})"
        ws = [c for c in cs if c["winner"] == "Y"]
        status = {c["status"] for c in cs}
        if len(status) != 1:
            errs.append(f"{label}: mixed statuses {status}")
        st = next(iter(status))
        if st == "called" and len(ws) != 1:
            errs.append(f"{label}: called race must have exactly 1 winner, has {len(ws)}")
        if st != "called" and ws:
            errs.append(f"{label}: {st} race must not name a winner")
        if st != "called" and any(c["winner"] == "Y" for c in cs):
            errs.append(f"{label}: winner set on unresolved race")
        if len(cs) < 1:
            errs.append(f"{label}: no candidates")
        if not all(c["source_url"] and c["as_of"] for c in cs):
            errs.append(f"{label}: missing source_url/as_of")
    return errs


def cross_check(results: list[dict], roster: list[dict]) -> list[str]:
    """Called House winners in results must be the roster occupant."""
    errs = []
    win = {(r["state"], r["district"]): r["candidate_name"] for r in results if r["office"] == "House" and r["winner"] == "Y"}
    for r in roster:
        if r["chamber"] == "House":
            exp = win.get((r["state"], r["district"]))
            if (exp or "") != r["name"]:
                errs.append(f"{r['state']}-{r['district']}: roster {r['name']!r} != result winner {exp!r}")
    return errs


def main() -> int:
    results = read(MANUAL / "results_2026.csv")
    roster = read(MANUAL / "roster_120th.csv")
    errs = validate_roster(roster) + validate_results(results) + cross_check(results, roster)
    for e in errs:
        print("ERROR:", e)
    print(f"{len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
