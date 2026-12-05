"""Write the synthetic example files in schema/examples/ (ticket #14).

Every value here is made up. State codes ZZ and YY, committee ids C999xxxxx and names like
"Example Donor 3" are deliberately not real, and every file sets meta.example = true, which
the contract check refuses in site/data/. The examples exist so the page tickets can build
against the shape, and so tests can check the schemas and size budgets. The Senate race is
padded past anything real (12 candidates, 10 spenders, full flow) as a worst case for size.

    python scripts/qa/contract_examples.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wpfyr.paths import REPO_ROOT

OUT = REPO_ROOT / "schema" / "examples"
METHOD = "pro_rata_receipts@1.0"


def meta() -> dict:
    return {
        "schema_version": "1.0",
        "generated_at": "2026-12-04T00:00:00Z",
        "data_as_of": {"fec_bulk": "2026-11-30", "fec_api": "2026-12-04", "results": "2026-11-30",
                       "state_status": "2026-11-30"},
        "sources": [
            {"id": "fec_bulk", "name": "Federal Election Commission bulk data (example)",
             "url": "https://www.fec.gov/data/browse-data/?tab=bulk-data", "retrieved": "2026-11-30",
             "license": "Public domain (U.S. government work, FEC)"},
            {"id": "results_wikipedia", "name": "Wikipedia election results (example)",
             "url": "https://en.wikipedia.org/wiki/2026_United_States_elections", "retrieved": "2026-11-30",
             "license": "CC BY-SA 4.0"},
            {"id": "census_adults", "name": "U.S. Census Bureau population estimates (example)",
             "url": "https://www.census.gov/programs-surveys/popest.html", "retrieved": "2026-11-30",
             "license": "Public domain (U.S. government work, Census)"},
            {"id": "example_news", "name": "Example news source", "url": "https://example.com/story",
             "retrieved": "2026-11-30", "license": "Fact cited with attribution; text not reproduced"},
        ],
        "methods": {METHOD: {"name": "Pro rata by committee receipts", "version": "1.0",
                             "methodology_url": "/methodology#donor-attribution"}},
        "example": True,
    }


def est(v):
    return {"value": v, "estimate": True, "method": METHOD}


def member(name, party, group, chamber, district=None, status="elected", incoming=False):
    return {"name": name, "party": party, "party_group": group, "chamber": chamber, "district": district,
            "bioguide_id": None, "incoming": incoming, "next_election": 2028 if chamber == "House" else 2032,
            "status": status,
            "positions": {"amendment": "no_record", "disclose": "cosponsor", "amendment_scopes": [],
                          "bill_ids": ["s3991-119"]},
            "contact_url": None}


def candidate(i, group, party, *, winner=None, pct=None, votes=None, ie=(0, 0), ec=0, coord=0, own=True,
              incumbent=False):
    return {
        "key": f"x-example-candidate-{i}", "name": f"Example Candidate {i}", "party": party, "party_group": group,
        "incumbent": incumbent, "winner": winner, "vote_pct": pct, "votes": votes,
        "outside": {"independent_expenditures": {"support": ie[0], "oppose": ie[1]},
                    "electioneering": ec, "party_coordinated": coord},
        "own_committee": ({"receipts": 2_500_000 + i, "disbursements": 2_400_000 + i,
                           "coverage_end": "2026-11-23", "source": "fec_bulk"} if own else None),
    }


def race(rid, chamber, district, *, seat_class=None, status="called", runoff_date=None, flags=(),
         candidates=(), spenders=(), donors=None):
    tot_ie = sum(c["outside"]["independent_expenditures"]["support"] + c["outside"]["independent_expenditures"]["oppose"]
                 for c in candidates)
    return {
        "meta": meta(),
        "race": {"id": rid, "chamber": chamber, "st": rid[:2], "district": district, "seat_class": seat_class,
                 "special": False, "at_large": district == "00", "status": status, "runoff_date": runoff_date,
                 "results_as_of": "2026-11-30", "results_source": "results_wikipedia"},
        "flags": list(flags),
        "candidates": list(candidates),
        "totals": {"independent_expenditures": tot_ie,
                   "electioneering": sum(c["outside"]["electioneering"] for c in candidates),
                   "party_coordinated": sum(c["outside"]["party_coordinated"] for c in candidates),
                   "spender_count": len(spenders), "source": "fec_bulk"},
        "spenders": list(spenders),
        "donors_behind": donors,
    }


def worst_case_senate() -> dict:
    groups = ["D", "R"] + ["other"] * 10
    parties = ["Democratic", "Republican"] + ["Libertarian", "Green", "Independent", "Constitution", "Working Class",
                                              "No Labels", "Unity", "Independent", "Libertarian", "Green"]
    cands = [candidate(i + 1, g, p, winner=(i == 0), pct=round(48.0 - i * 4, 1) if i < 2 else 0.4,
                       votes=1_000_000 - i * 50_000, ie=(40_000_000 - i * 1_000_000, 35_000_000 - i * 1_000_000) if i < 2 else (0, 0),
                       ec=250_000 if i < 2 else 0, coord=1_500_000 if i < 2 else 0, incumbent=(i == 1))
             for i, (g, p) in enumerate(zip(groups, parties))]
    spenders = [{
        "committee_id": f"C9990000{i}", "name": f"Example Outside Group Number {i} for a Long Committee Name",
        "committee_type": "O" if i % 2 else "V", "total": 7_000_000 - i * 400_000,
        "by_candidate": [{"key": "x-example-candidate-1", "support": 3_000_000 - i * 100_000, "oppose": 0},
                         {"key": "x-example-candidate-2", "support": 0, "oppose": 4_000_000 - i * 300_000}],
        "undisclosed_share": est(round(0.05 * i, 2)),
    } for i in range(10)]
    nodes = ([{"id": f"d{i}", "label": f"Example Donor {i}", "kind": "donor"} for i in range(5)]
             + [{"id": "p0", "label": "Example Nonprofit (does not disclose donors)", "kind": "pass_through"},
                {"id": "u", "label": "Unknown source", "kind": "unknown_source"}]
             + [{"id": f"c{i}", "label": f"Example Outside Group Number {i}", "kind": "committee"} for i in range(6)]
             + [{"id": "o", "label": "Other donors and groups", "kind": "other"},
                {"id": "ads", "label": "Ads and other outside spending in this race", "kind": "ads"}])
    links = ([{"from": f"d{i}", "to": f"c{i}", "amount": est(1_000_000 * (5 - i))} for i in range(5)]
             + [{"from": "u", "to": "p0", "amount": est(2_000_000)}, {"from": "p0", "to": "c5", "amount": est(2_000_000)}]
             + [{"from": f"c{i}", "to": "ads", "amount": est(3_000_000)} for i in range(6)]
             + [{"from": "o", "to": "ads", "amount": est(60_000_000)}])
    donors = {
        "method": METHOD, "base": 151_500_000,
        "breakdown": {"itemized_donors": est(0.62), "unitemized": est(0.08), "undisclosed": est(0.17),
                      "unexplained": est(0.03), "not_analysed": est(0.10)},
        "from_1m_donors_share": est(0.55),
        "top": [{"name": f"EXAMPLE DONOR {i}", "type": t, "state": "ZZ", "discloses_donors": d,
                 "amount": est(5_000_000 - i * 500_000), "via": [f"C9990000{i}", f"C9990000{i + 1}"]}
                for i, (t, d) in enumerate([("individual", None), ("corporation", None), ("nonprofit_501c4", False),
                                            ("union", None), ("pac", None)])],
        "flow": {"nodes": nodes, "links": links,
                 "text": "Example: five donors gave through six outside groups; one nonprofit that does not disclose "
                         "its donors passed an estimated $2 million to one group."},
    }
    # unexplained + not_analysed = 0.13, over 0.10, so the card must say the estimate is incomplete
    return race("ZZ-S2", "Senate", None, seat_class=2, flags=["estimate_incomplete"], candidates=cands,
                spenders=spenders, donors=donors)


def main(out: Path = OUT) -> None:
    files = {}
    files["races/ZZ-S2.json"] = worst_case_senate()
    files["races/ZZ-01.json"] = race(
        "ZZ-01", "House", "01", flags=["no_outside_spending", "no_vote_counts"],
        candidates=[candidate(1, "R", "Republican", winner=True, pct=61.2, incumbent=True),
                    candidate(2, "D", "Democratic", winner=False, pct=38.8)])
    files["races/ZZ-02.json"] = race(
        "ZZ-02", "House", "02", status="runoff", runoff_date="2026-12-12",
        flags=["runoff_pending", "no_vote_counts"],
        candidates=[dict(candidate(1, "D", "Democratic", pct=44.0, ie=(500_000, 0)), advances_to_runoff=True),
                    dict(candidate(2, "R", "Republican", pct=41.0, ie=(0, 300_000)), advances_to_runoff=True),
                    candidate(3, "other", "Independent", winner=False, pct=15.0, own=False)],
        spenders=[{"committee_id": "C99900010", "name": "Example Outside Group", "committee_type": "O",
                   "total": 800_000, "by_candidate": [{"key": "x-example-candidate-1", "support": 500_000, "oppose": 0},
                                                      {"key": "x-example-candidate-2", "support": 0, "oppose": 300_000}],
                   "undisclosed_share": None}],
        donors={"method": METHOD, "base": 800_000,
                "breakdown": {"itemized_donors": est(0.0), "unitemized": est(0.0), "undisclosed": est(0.0),
                              "unexplained": est(0.0), "not_analysed": est(1.0)},
                "from_1m_donors_share": est(0.0), "top": [],
                "flow": {"nodes": [], "links": [], "text": "Example: the group's receipts were not analysed."}})
    for c in files["races/ZZ-02.json"]["candidates"][:2]:
        c["winner"] = None
    files["races/ZZ-02.json"]["flags"].append("estimate_incomplete")
    files["races/ZZ-03.json"] = race(
        "ZZ-03", "House", "03", flags=["uncontested", "no_outside_spending", "no_vote_counts"],
        candidates=[candidate(1, "D", "Democratic", winner=True, pct=None)])
    files["races/YY-00.json"] = race(
        "YY-00", "House", "00", flags=["no_outside_spending", "no_vote_counts"],
        candidates=[candidate(1, "R", "Republican", winner=True, pct=70.0),
                    candidate(2, "D", "Democratic", winner=False, pct=30.0)])

    status = {"amendment_resolution": "legislature", "amendment_resolution_year": 2012,
              "corporate_powers": "pending_bill", "corporate_powers_detail": "Example bill, not real.",
              "initiative_statute": "direct", "initiative_constitutional": "none",
              "legislature_next_session": "2027-01", "notes": None,
              "sources": ["https://example.com/state-status"], "last_verified": "2026-11-30"}
    action = {"situation": "pending_bill|yes|yes", "primary": "back_pending_bill",
              "secondary": ["join_group", "call_congress"]}

    def district(rid, d, m):
        out = files[f"races/{rid}.json"]["totals"]["independent_expenditures"]
        return {"race_id": rid, "district": d, "at_large": d == "00", "member": m, "outside_total": out}

    files["states/ZZ.json"] = {
        "meta": meta(), "st": "ZZ", "name": "Example State", "voting_members": True, "status": status,
        "action": action,
        "senators": [member("Example Senator A", "Democratic", "D", "Senate", incoming=True),
                     member("Example Senator B", "Republican", "R", "Senate", status="continuing")],
        "senate_races": ["ZZ-S2"],
        "districts": [district("ZZ-01", "01", member("Example Representative 1", "Republican", "R", "House", "01")),
                      district("ZZ-02", "02", None),
                      district("ZZ-03", "03", member("Example Representative 3", "Democratic", "D", "House", "03",
                                                     incoming=True))],
    }
    files["states/YY.json"] = {
        "meta": meta(), "st": "YY", "name": "Example At-large State", "voting_members": True,
        "status": dict(status, corporate_powers="none", amendment_resolution="none", initiative_statute="none"),
        "action": {"situation": "none|no|no", "primary": "pass_amendment_resolution", "secondary": ["call_congress"]},
        "senators": [], "senate_races": [],
        "districts": [district("YY-00", "00", member("Example Representative At-large", "Republican", "R", "House", "00"))],
    }
    files["states/XX.json"] = {
        "meta": meta(), "st": "XX", "name": "Example District (like DC: delegate only)", "voting_members": False,
        "status": dict(status, corporate_powers="none", amendment_resolution="none", initiative_statute="direct"),
        "action": {"situation": "none|no|yes", "primary": "pass_amendment_resolution", "secondary": ["call_congress"]},
        "senators": [], "senate_races": [], "districts": [],
    }

    files["zip/999.json"] = {
        "meta": meta(), "prefix": "999",
        "zips": {"99901": [{"st": "ZZ", "d": "01", "share": 1.0}],
                 "99902": [{"st": "ZZ", "d": "02", "share": 0.712}, {"st": "ZZ", "d": "03", "share": 0.281},
                           {"st": "ZZ", "d": "01", "share": 0.007}],
                 "99903": [{"st": "YY", "d": "00", "share": 1.0}],
                 "99904": [{"st": "XX", "d": "98", "share": 1.0}],
                 "99905": [{"st": "PR", "d": "98", "share": 1.0, "territory": True}]},
    }

    library = {
        aid: {"title": t, "why": "Example reason, one sentence.", "how": ["Example step one.", "Example step two."],
              "org_ids": ["example_org"], "official_link_types": lt}
        for aid, t, lt in [("back_pending_bill", "Ask legislators to back the bill", ["state_legislature_bill_tracker"]),
                           ("pass_amendment_resolution", "Ask for an amendment resolution", ["state_legislature_bill_tracker"]),
                           ("join_group", "Join a group near you", []),
                           ("call_congress", "Ask your members of Congress", ["house_member_contact", "senate_member_contact"])]
    }
    files["national.json"] = {
        "meta": meta(),
        "headline": [
            {"id": "example_total_cost", "label": "Example: projected cost of the midterms", "value": 11_900_000_000,
             "unit": "USD", "kind": "projection", "as_of": "2026-10-31", "source": "example_news"},
            {"id": "example_super_pac_share", "label": "Example: share of super PAC money from $1M+ donors",
             "value": 0.5, "unit": "percent", "kind": "estimate", "method": METHOD, "as_of": "2026-11-30",
             "source": "fec_bulk"},
        ],
        "concentration": {
            "super_pac_receipts": 5_000_000_000,
            "from_1m_donors": {"amount": 3_000_000_000, "share": 0.6, "donor_count": 500},
            "itemized_donor_count": 1_000_000,
            "top_donor_shares": {"top10": 0.2, "top50": 0.4, "top100": 0.5},
            "single_donor_majority_pacs": 40,
            "undisclosed_share": est(0.1),
            "by_party_group": [{"party_group": g, "outside_support": 1_000_000_000, "outside_oppose": 1_000_000_000,
                                "from_1m_donors_share": est(0.6), "undisclosed_share": est(0.1)} for g in ("D", "R", "other")],
            "comparison": [{"headline_id": "example_total_cost", "note": "Example: different snapshot dates."}],
            "source": "fec_bulk",
        },
        "unit_chart": {"mark_usd": 10_000_000, "marks_total": 500, "marks_from_1m_donors": 300, "donors_1m": 500,
                       "donors_all": 1_000_000, "us_adults": 260_000_000, "us_adults_source": "census_adults",
                       "text": "Example: 500 donors gave 60% of all super PAC money."},
        "states": [{"st": s, "name": n, "amendment_resolution": "none", "corporate_powers": "none",
                    "initiative": True, "tile": [i, 0]} for i, (s, n) in enumerate([("XX", "Example District"),
                                                                                    ("YY", "Example At-large State"),
                                                                                    ("ZZ", "Example State")])],
        "state_status_last_verified": "2026-11-30",
        "actions": {
            "organizations": [{"id": "example_org", "name": "Example Organization", "url": "https://example.com/",
                               "description": "Example description in our own words.", "approach": ["organizing"],
                               "position_on_amendment": "no_position", "volunteer_url": None}],
            "library": library,
            "talking_points": [{"id": "example_point", "text": "Example talking point.",
                                "sources": ["https://example.com/story"]}],
        },
        "zip_shard_digits": 3,
    }

    for rel, doc in files.items():
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {len(files)} files to {out}")


if __name__ == "__main__":
    main()
