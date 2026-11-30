"""Gather 2026 congressional results and build the 120th Congress roster (ticket #9).

Inputs (downloaded into $WPFYR_RAW_DIR/results/ with provenance recorded):
  * Wikipedia wikitext of the 2026 House and Senate election pages, pinned to a
    revision (CC BY-SA 4.0). A compilation of AP-called results; used as a pointer.
  * unitedstates/congress-legislators legislators-current.csv (CC0): bioguide and
    FEC ids for people already in Congress.

Outputs: data/manual/results_2026.csv and data/manual/roster_120th.csv.
Never infers a winner: a race with no winner marker on the page is `uncalled`.

Run: WPFYR_RAW_DIR=... uv run python scripts/gather/results_2026.py
"""
from __future__ import annotations

import csv
import json
import re
import sys
import unicodedata
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wpfyr.paths import REPO_ROOT  # noqa: E402
from wpfyr.provenance import USER_AGENT, download  # noqa: E402
from wpfyr.wikitext_results import clean_name, parse_candidates  # noqa: E402

HOUSE_TITLE = "2026_United_States_House_of_Representatives_elections"
SENATE_TITLE = "2026_United_States_Senate_elections"
# Revisions pinned so the parse is reproducible (retrieved 2026-11-30).
HOUSE_REV = 1388912725
SENATE_REV = 1388899408
AS_OF = "2026-11-30"
WP = "https://en.wikipedia.org/w/index.php"
LEGISLATORS_URL = "https://unitedstates.github.io/congress-legislators/legislators-current.csv"
OUT = REPO_ROOT / "data" / "manual"

STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA",
    "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA",
    "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS",
    "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH",
    "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
    "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
    "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN",
    "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}
DELEGATES = {"DC", "GU", "VI", "AS", "MP", "PR"}


def norm_party(p: str) -> str:
    p = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", p).strip()
    if p == "IPF":
        p = "Independent Party of Florida"
    low = p.lower()
    if low in {"dfl", "minnesota democratic–farmer–labor", "minnesota democratic-farmer-labor"}:
        return "Democratic"
    if low == "democrat":
        return "Democratic"
    if low.startswith("independent"):
        return "Independent"
    return p


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def fetch_wikitext(title: str, rev: int) -> Path:
    url = f"{WP}?title={title}&oldid={rev}&action=raw"
    return download(
        url,
        f"results/wikipedia_{title}_{rev}.wikitext",
        license="Wikipedia text is CC BY-SA 4.0 (facts compiled from AP and state officials); "
        "used as a pointer, underlying sources cited in results_2026.md",
        notes=f"Pinned revision {rev}",
    )


def permalink(title: str, rev: int) -> str:
    return f"{WP}?title={title}&oldid={rev}"


# --------------------------------------------------------------------- House
def parse_house(text: str) -> list[dict]:
    start = text.index("\n==Alabama==")
    body = text[start:]
    parts = re.split(r"\n!(?:rowspan=\d+ ?\|)?\{\{ushr\|", body)[1:]
    url = permalink(HOUSE_TITLE, HOUSE_REV)
    rows: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for part in parts:
        head = part.split("}}")[0].split("|")
        st, dist = head[0], head[1]
        if st in DELEGATES:
            continue
        dist = "00" if dist == "AL" else f"{int(dist):02d}"
        if (st, dist) in seen:
            continue
        seen.add((st, dist))
        cands, stage = parse_candidates(part)
        winners = [c for c in cands if c["winner"]]
        if stage == "runoff_pending":
            status, wcode = "runoff", "uncalled"
            runoff_names = {c["name"] for c in cands if c["runoff"]}
            # keep first-round list (with %) and mark who advanced
            cands = [c for c in cands if not c["runoff"]]
            note_runoff = runoff_names
        elif len(winners) == 1:
            status, wcode, note_runoff = "called", "Y", set()
        elif len(winners) == 0:
            status, wcode, note_runoff = "uncalled", "uncalled", set()
        else:
            raise ValueError(f"{st}-{dist}: {len(winners)} winners marked")
        for c in cands:
            if status == "called":
                w = "Y" if c["winner"] else "N"
            elif status == "runoff":
                # finalists await the runoff; everyone else is eliminated
                w = "uncalled" if c["name"] in note_runoff else "N"
            else:
                w = "uncalled"
            rows.append({
                "office": "House", "state": st, "district": dist,
                "candidate_name": c["name"], "party": norm_party(c["party"]),
                "votes": "", "vote_pct": c["pct"], "winner": w, "status": status,
                "source_url": url, "as_of": AS_OF,
            })
    return rows


# -------------------------------------------------------------------- Senate
def parse_senate(text: str) -> list[dict]:
    start = text.index("\n== Alabama ==")
    secs = re.split(r"\n== (.*?) ==\n", text[start:])
    url = permalink(SENATE_TITLE, SENATE_REV)
    rows = []
    for k in range(1, len(secs), 2):
        title, body = secs[k], secs[k + 1]
        name = re.sub(r"\s*\(special\)", "", title)
        if name not in STATES:
            continue
        special = "(special)" in title
        box = body.split("\n}}\n")[0]
        cands = []
        for n in range(1, 9):
            m = re.search(rf"^\|\s*(?:nominee|candidate){n}\s*= (.*)$", box, re.M)
            if not m:
                continue

            def g(f, n=n):
                mm = re.search(rf"^\|\s*{f}{n}\s*= (.*)$", box, re.M)
                return mm.group(1).strip() if mm else ""

            votes = g("popular_vote").replace("'''", "").replace(",", "")
            pct = g("percentage").replace("'''", "").rstrip("%")
            party = re.sub(r"\s*\(United States\)|^Independent politician$", lambda x: "Independent" if x.group(0).startswith("Ind") else "", g("party")).strip()
            party = re.sub(r"\s*Party$", "", party)
            cands.append({
                "name": clean_name(m.group(1)),
                "winner": m.group(1).strip().startswith("'''"),
                "party": party, "votes": votes, "pct": pct,
            })
        winners = [c for c in cands if c["winner"]]
        if len(winners) != 1:
            status, wcode = "uncalled", "uncalled"
        else:
            status, wcode = "called", "Y"
        for c in cands:
            w = ("Y" if c["winner"] else "N") if status == "called" else "uncalled"
            rows.append({
                "office": "Senate-special" if special else "Senate", "state": STATES[name],
                "district": "", "candidate_name": c["name"], "party": norm_party(c["party"]),
                "votes": c["votes"], "vote_pct": c["pct"], "winner": w, "status": status,
                "source_url": url, "as_of": AS_OF,
            })
    return rows


# ------------------------------------------------------------------- Roster
def load_legislators(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


# Common short forms. Matching is by state + last name + given name (never last name alone:
# successors with the same surname, e.g. IL-04 Patty Garcia vs Jesus "Chuy" Garcia, are different people).
ALIASES = {
    "bob": {"robert"}, "bill": {"william"}, "lou": {"luis"}, "greg": {"gregory"},
    "mike": {"michael"}, "dan": {"daniel"}, "jim": {"james"}, "tom": {"thomas"},
    "chris": {"christopher"}, "joe": {"joseph"}, "dave": {"david"}, "rick": {"richard"},
}


def match_person(name: str, state: str, legs: list[dict]) -> dict | None:
    n = strip_accents(name).lower().replace(".", "").replace(",", "")
    n = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", n).strip()
    toks = n.split()
    hits = []
    for p in legs:
        if p["state"] != state:
            continue
        last = strip_accents(p["last_name"]).lower().replace(".", "")
        last = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", last).strip()
        if not (n.endswith(" " + last) or n == last):
            continue
        first = strip_accents(p["first_name"]).lower().replace(".", "")
        nick = strip_accents(p["nickname"]).lower()
        full = strip_accents(p["full_name"]).lower().replace(".", "").replace('"', "").split()
        given = {first, *(nick.split())}
        given |= {a for g in list(given) for a in ALIASES.get(toks[0], ()) if a == g}
        if toks[0] in full or toks[0] in given or ALIASES.get(toks[0], set()) & set(full):
            hits.append(p)
    return hits[0] if len(hits) == 1 else None


def fec_id(person: dict | None, chamber: str) -> str:
    if not person:
        return ""
    want = "H" if chamber == "House" else "S"
    ids = [i for i in person["fec_ids"].split(",") if i.startswith(want)]
    return ids[0] if len(ids) == 1 else ""  # blank rather than guess when ambiguous


def build_roster(results: list[dict], legs: list[dict]) -> list[dict]:
    rows: list[dict] = []
    house_url = permalink(HOUSE_TITLE, HOUSE_REV)
    senate_url = permalink(SENATE_TITLE, SENATE_REV)
    cur_house = {p["bioguide_id"] for p in legs if p["type"] == "rep"}
    cur_sen = {p["bioguide_id"] for p in legs if p["type"] == "sen"}
    sources = f"{LEGISLATORS_URL} (ids)"

    # House: winners; races not yet decided become explicit placeholder rows.
    by_race = defaultdict(list)
    for r in results:
        if r["office"] == "House":
            by_race[(r["state"], r["district"])].append(r)
    for (st, dist), cs in sorted(by_race.items()):
        win = [c for c in cs if c["winner"] == "Y"]
        if win:
            w = win[0]
            p = match_person(w["candidate_name"], st, legs)
            rows.append({
                "chamber": "House", "state": st, "district": dist, "name": w["candidate_name"],
                "party": w["party"], "bioguide_id": p["bioguide_id"] if p else "",
                "fec_candidate_id": fec_id(p, "House"),
                "incoming": "N" if p and p["bioguide_id"] in cur_house else "Y",
                "next_election": "2028", "status": "elected",
                "source_url": f"{house_url} ; {sources}" if p else house_url,
            })
        else:
            rows.append({
                "chamber": "House", "state": st, "district": dist, "name": "",
                "party": "", "bioguide_id": "", "fec_candidate_id": "", "incoming": "",
                "next_election": "2028", "status": cs[0]["status"],
                "source_url": house_url,
            })

    # Senate: 2026 winners + holdovers not up in 2026.
    won_states: dict[str, list[dict]] = defaultdict(list)
    sen_class_by_state: dict[str, set[str]] = defaultdict(set)
    for p in legs:
        if p["type"] == "sen":
            sen_class_by_state[p["state"]].add(p["senate_class"])
    for r in results:
        if r["office"].startswith("Senate") and r["winner"] == "Y":
            won_states[r["state"]].append(r)
    special_states = {r["state"] for r in results if r["office"] == "Senate-special"}
    up = {}  # (state) -> list of seat classes filled in 2026
    for st, ws in won_states.items():
        for w in ws:
            p = match_person(w["candidate_name"], st, legs)
            cls = "3" if w["office"] == "Senate-special" else "2"
            nxt = {"3": "2028", "2": "2032"}[cls]
            rows.append({
                "chamber": "Senate", "state": st, "district": "", "name": w["candidate_name"],
                "party": w["party"], "bioguide_id": p["bioguide_id"] if p else "",
                "fec_candidate_id": fec_id(p, "Senate"),
                "incoming": "N" if p and p["bioguide_id"] in cur_sen else "Y",
                "next_election": nxt, "status": "elected",
                "source_url": f"{senate_url} ; {sources}" if p else senate_url,
            })
            up.setdefault(st, []).append(cls)
    # Seats whose 2026 race has no called winner: keep the seat, leave it blank.
    races = defaultdict(list)
    for r in results:
        if r["office"].startswith("Senate"):
            races[(r["office"], r["state"])].append(r)
    for (office, st), cs in sorted(races.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        if any(c["winner"] == "Y" for c in cs):
            continue
        rows.append({
            "chamber": "Senate", "state": st, "district": "", "name": "", "party": "",
            "bioguide_id": "", "fec_candidate_id": "", "incoming": "",
            "next_election": "2028" if office == "Senate-special" else "2032",
            "status": cs[0]["status"], "source_url": senate_url,
        })
    for p in sorted((x for x in legs if x["type"] == "sen"), key=lambda x: (x["state"], x["last_name"])):
        st, cls = p["state"], p["senate_class"]
        # class 2 seats and the special-election seats are replaced by the winners above
        if cls == "2":
            continue
        if st in special_states and cls == "3":
            continue  # the special-election seat; filled above or by a placeholder below
        nxt = {"1": "2030", "3": "2028"}[cls]
        rows.append({
            "chamber": "Senate", "state": st, "district": "", "name": p["full_name"],
            "party": norm_party(p["party"]), "bioguide_id": p["bioguide_id"],
            "fec_candidate_id": fec_id(p, "Senate"), "incoming": "N", "next_election": nxt,
            "status": "holdover (not up in 2026)", "source_url": sources,
        })
    return rows


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


RESULT_FIELDS = ["office", "state", "district", "candidate_name", "party", "votes", "vote_pct",
                 "winner", "status", "source_url", "as_of"]
ROSTER_FIELDS = ["chamber", "state", "district", "name", "party", "bioguide_id", "fec_candidate_id",
                 "incoming", "next_election", "status", "source_url"]


def main() -> None:
    house = fetch_wikitext(HOUSE_TITLE, HOUSE_REV).read_text()
    senate = fetch_wikitext(SENATE_TITLE, SENATE_REV).read_text()
    legs_path = download(LEGISLATORS_URL, "results/legislators-current.csv",
                         license="CC0 1.0 (unitedstates/congress-legislators)",
                         notes="Snapshot is the 119th Congress; used only for bioguide/FEC ids")
    legs = load_legislators(legs_path)
    results = parse_house(house) + parse_senate(senate)
    results.sort(key=lambda r: (r["office"] != "House", r["state"], r["district"],
                                {"Y": 0, "uncalled": 1, "N": 2}[r["winner"]],
                                -float(r["vote_pct"] or 0)))
    write_csv(OUT / "results_2026.csv", results, RESULT_FIELDS)
    roster = build_roster(results, legs)
    roster.sort(key=lambda r: (r["chamber"] != "House", r["state"], r["district"], r["name"]))
    write_csv(OUT / "roster_120th.csv", roster, ROSTER_FIELDS)
    print(f"results rows: {len(results)}; roster rows: {len(roster)}")


if __name__ == "__main__":
    main()
