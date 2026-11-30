"""Build data/processed/member_positions.csv from the Congress.gov API.

Reads the bills in data/manual/congress_bills.yaml, fetches each bill's detail,
cosponsors (with dates and withdrawals) and actions (for recorded votes), plus
the list of current 119th members, and writes:

  data/processed/member_positions.csv   one row per 120th-roster / current 119th member
  data/processed/bill_cosponsors.csv    every sponsor and cosponsor record, withdrawn included
  data/processed/bill_votes.csv         recorded roll-call votes (header only if none)

Needs CONGRESS_API_KEY in the environment. Responses are cached under
$WPFYR_RAW_DIR/congress/ and recorded in data/manifest.json without the key.
"""
from __future__ import annotations

import argparse
import csv
import logging
import sys
from collections import Counter
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wpfyr import congress as cg  # noqa: E402
from wpfyr.paths import REPO_ROOT  # noqa: E402

BILLS = REPO_ROOT / "data" / "manual" / "congress_bills.yaml"
ROSTER = REPO_ROOT / "data" / "manual" / "roster_120th.csv"
OUT = REPO_ROOT / "data" / "processed"
log = logging.getLogger("congress_positions")

COSPONSOR_COLS = ["bill_id", "role", "bioguide_id", "name", "party", "state", "district",
                  "sponsorship_date", "original_cosponsor", "withdrawn_date"]
VOTE_COLS = ["bill_id", "date", "chamber", "roll_number", "url", "action"]


def run(client: cg.Client, bills: list[dict], roster: list[dict], out: Path, refresh: bool = False) -> list[dict]:
    members = [cg.normalize_member(m) for m in client.get_all("member/congress/119", "members",
                                                              {"currentMember": "true"})]
    cosponsors: dict[str, list[dict]] = {}
    sponsor_rows, vote_rows = [], []
    for b in bills:
        base = f"bill/{b['congress']}/{b['type'].lower()}/{b['number']}"
        detail = client.get(base, refresh=refresh)["bill"]
        sp = detail["sponsors"][0]
        if sp["bioguideId"] != b["sponsor_bioguide_id"]:
            raise SystemExit(f"{b['id']}: sponsor in API ({sp['bioguideId']}) differs from congress_bills.yaml")
        cs = cg.normalize_cosponsors(client.get_all(f"{base}/cosponsors", "cosponsors"))
        count = client.get(f"{base}/cosponsors", {"limit": 1, "offset": 0})["pagination"]
        if count.get("countIncludingWithdrawnCosponsors", len(cs)) != len(cs):
            log.warning("%s: list has %d cosponsors but the API counts %d with withdrawn", b["id"], len(cs),
                        count["countIncludingWithdrawnCosponsors"])
        cosponsors[b["id"]] = cs
        sponsor_rows.append({"bill_id": b["id"], "role": "sponsor", "bioguide_id": sp["bioguideId"],
                             "name": sp["fullName"], "party": sp.get("party", ""), "state": sp.get("state", ""),
                             "district": sp.get("district", ""), "sponsorship_date": detail["introducedDate"]})
        for c in cs:
            sponsor_rows.append({"bill_id": b["id"], "role": "cosponsor", **c})
        for v in cg.recorded_votes(client.get_all(f"{base}/actions", "actions")):
            vote_rows.append({"bill_id": b["id"], **v})
        log.info("%s: %d cosponsors, sponsor %s", b["id"], len(cs), sp["fullName"])
    rows = cg.compute_positions(roster, members, bills, cosponsors)
    cg.write_csv(out / "member_positions.csv", rows, cg.POSITION_COLUMNS)
    cg.write_csv(out / "bill_cosponsors.csv", sponsor_rows, COSPONSOR_COLS)
    cg.write_csv(out / "bill_votes.csv", vote_rows, VOTE_COLS)
    return rows


def summarize(rows: list[dict]) -> None:
    c = Counter((r["chamber"], r["amendment"], r["disclose"]) for r in rows)
    for k, n in sorted(c.items()):
        log.info("%s amendment=%s disclose=%s: %d", *k, n)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--refresh", action="store_true", help="re-fetch bill details even if cached")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    import os
    if not os.environ.get("CONGRESS_API_KEY"):
        log.error("CONGRESS_API_KEY is not set; skipping (see docs/data-sources.md)")
        return 0 if (OUT / "member_positions.csv").exists() else 1
    bills = yaml.safe_load(BILLS.read_text())["bills"]
    with open(ROSTER, newline="") as f:
        roster = list(csv.DictReader(f))
    rows = run(cg.Client(), bills, roster, OUT, refresh=args.refresh)
    summarize(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
