"""Congress.gov API client with an on-disk cache, and the position logic.

The key comes from $CONGRESS_API_KEY and is never logged, cached or recorded:
cache files hold response bodies only, and manifest URLs have `api_key` removed.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from .paths import raw_dir
from .provenance import USER_AGENT, record

API = "https://api.congress.gov/v3"
LICENSE = "Public domain (U.S. government work, Library of Congress / Congress.gov API; api.data.gov terms apply)"
GROUPS = ("amendment", "disclose")
BILL_TYPE_URL = {"HJRES": "house-joint-resolution", "SJRES": "senate-joint-resolution",
                 "HR": "house-bill", "S": "senate-bill"}


def redact(text: str) -> str:
    return re.sub(r"(api_key=)[^&\s\"']*", r"\1REDACTED", text, flags=re.I)


def public_url(path: str, params: dict | None = None) -> str:
    """The request URL without the key (this is what the manifest stores)."""
    q = {k: v for k, v in (params or {}).items() if k.lower() != "api_key"}
    q["format"] = "json"
    return f"{API}/{path.strip('/')}?{urllib.parse.urlencode(sorted(q.items()))}"


def _cache_name(path: str, params: dict) -> str:
    stem = re.sub(r"[^A-Za-z0-9]+", "_", path.strip("/"))
    extra = "_".join(f"{k}{v}" for k, v in sorted(params.items()))
    extra = re.sub(r"[^A-Za-z0-9]+", "_", extra)
    return f"congress/{stem}__{extra or 'all'}.json"


def _default_fetch(url: str) -> bytes:
    key = os.environ["CONGRESS_API_KEY"]
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}api_key={key}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Congress.gov HTTP {e.code} for {public_url(urllib.parse.urlsplit(url).path.removeprefix('/v3'))}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Congress.gov request failed: {redact(str(e.reason))}") from None


class Client:
    def __init__(self, fetch: Callable[[str], bytes] | None = None, manifest_path: Path | None = None,
                 delay: float = 0.15):
        self.fetch = fetch or _default_fetch
        self.manifest_path = manifest_path
        self.delay = delay if fetch is None else 0.0

    def get(self, path: str, params: dict | None = None, *, refresh: bool = False) -> dict:
        params = dict(params or {})
        rel = _cache_name(path, params)
        target = raw_dir() / rel
        if target.exists() and not refresh:
            return json.loads(target.read_text())
        url = public_url(path, params)
        if self.delay:
            time.sleep(self.delay)
        body = self.fetch(url)
        data = json.loads(body)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, sort_keys=True))
        record(url, rel, license=LICENSE, notes="Congress.gov API response (key not recorded)",
               manifest_path=self.manifest_path)
        return data

    def get_all(self, path: str, key: str, params: dict | None = None, page: int = 250) -> list[dict]:
        out: list[dict] = []
        offset = 0
        while True:
            d = self.get(path, {**(params or {}), "limit": page, "offset": offset})
            items = d.get(key) or []
            out += items
            offset += page
            if not items or offset >= d.get("pagination", {}).get("count", 0):
                return out


def bill_id(b: dict) -> str:
    return f"{b['type'].lower()}{b['number']}-{b.get('congress', 119)}"


def bill_url(congress: int, typ: str, number: int) -> str:
    return f"https://www.congress.gov/bill/{congress}th-congress/{BILL_TYPE_URL[typ.upper()]}/{number}"


def normalize_cosponsors(items: list[dict]) -> list[dict]:
    rows = []
    for c in items:
        rows.append({
            "bioguide_id": c.get("bioguideId") or c.get("bioguideNumber") or "",
            "name": c.get("fullName", ""),
            "party": c.get("party", ""),
            "state": c.get("state", ""),
            "district": "" if c.get("district") is None else str(c["district"]),
            "sponsorship_date": c.get("sponsorshipDate") or "",
            "original_cosponsor": bool(c.get("isOriginalCosponsor")),
            "withdrawn_date": c.get("sponsorshipWithdrawnDate") or "",
        })
    return rows


def recorded_votes(actions: list[dict]) -> list[dict]:
    rows = []
    for a in actions:
        for v in a.get("recordedVotes") or []:
            rows.append({"date": v.get("date") or a.get("actionDate", ""), "chamber": v.get("chamber", ""),
                         "roll_number": v.get("rollNumber", ""), "url": v.get("url", ""),
                         "action": a.get("text", "")})
    return rows


def _surname(name: str) -> str:
    if "," in name:
        n = name.split(",")[0]
    else:
        parts = [w for w in name.split() if w.strip(".").lower() not in ("jr", "sr", "ii", "iii", "iv")]
        n = parts[-1] if parts else ""
    return re.sub(r"[^a-z]", "", n.lower())


def match_119th(row: dict, members: list[dict]) -> str:
    """Bioguide id of a 119th member matching a roster row with no id, else ''.

    Requires same chamber and state, and the same surname (and the same
    district for House). Ambiguous matches return ''.
    """
    if not _surname(row["name"]):
        return ""
    hits = [m for m in members
            if m["chamber"] == row["chamber"] and m["state"] == row["state"]
            and _surname(m["name"]) == _surname(row["name"])
            and (row["chamber"] == "Senate" or str(m["district"]).zfill(2) == str(row["district"]).zfill(2)
                 or m["district"] in ("", None))]
    return hits[0]["bioguide_id"] if len(hits) == 1 else ""


def compute_positions(roster: list[dict], members_119: list[dict], bills: list[dict],
                      cosponsors: dict[str, list[dict]]) -> list[dict]:
    """One row per roster member and per current 119th member.

    `bills` are the entries of congress_bills.yaml (id, group, sponsor_bioguide_id);
    `cosponsors` maps bill id to normalized cosponsor rows.
    """
    by_id = {m["bioguide_id"]: m for m in members_119}
    people: dict[str, dict] = {}
    new_rows: list[dict] = []
    for r in roster:
        bg = r.get("bioguide_id") or match_119th(r, members_119)
        base = {"name": r["name"], "chamber": r["chamber"], "state": r["state"],
                "district": r["district"], "party": r["party"], "in_roster_120th": "Y"}
        if bg:
            people[bg] = {"bioguide_id": bg, **base}
        else:
            new_rows.append({"bioguide_id": "", **base})
    for bg, m in by_id.items():
        if bg not in people:
            people[bg] = {"bioguide_id": bg, "name": m["name"], "chamber": m["chamber"], "state": m["state"],
                          "district": m["district"], "party": m["party"], "in_roster_120th": "N"}

    def status_for(bg: str, group: str):
        sponsor, cos, wd = [], [], []
        for b in bills:
            if b["group"] != group:
                continue
            if b["sponsor_bioguide_id"] == bg:
                sponsor.append(b)
            for c in cosponsors.get(b["id"], []):
                if c["bioguide_id"] == bg:
                    (wd if c["withdrawn_date"] else cos).append(b)
        st = "sponsor" if sponsor else "cosponsor" if cos else "no_record"
        return st, sponsor + cos, wd

    out = []
    for p in list(people.values()) + new_rows:
        row = dict(p)
        used, withdrawn = [], []
        for g in GROUPS:
            if not p["bioguide_id"]:
                row[g] = "not_in_119th"
                continue
            st, hit, wd = status_for(p["bioguide_id"], g)
            row[g] = st
            used += hit
            withdrawn += wd
        uniq = list(dict.fromkeys(b["id"] for b in used))
        row["bill_ids"] = ";".join(uniq)
        row["source_urls"] = ";".join(dict.fromkeys(b["url"] for b in used))
        row["withdrawn_bill_ids"] = ";".join(dict.fromkeys(b["id"] for b in withdrawn))
        out.append(row)
    out.sort(key=lambda r: (r["chamber"], r["state"], str(r["district"]), r["name"]))
    return out


POSITION_COLUMNS = ["bioguide_id", "name", "chamber", "state", "district", "party",
                    "amendment", "disclose", "bill_ids", "source_urls",
                    "withdrawn_bill_ids", "in_roster_120th"]


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
    "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID",
    "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
    "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
    "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
    "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
    "Wisconsin": "WI", "Wyoming": "WY", "District of Columbia": "DC", "American Samoa": "AS", "Guam": "GU",
    "Northern Mariana Islands": "MP", "Puerto Rico": "PR", "Virgin Islands": "VI",
}
PARTY_NAMES = {"D": "Democratic", "R": "Republican", "I": "Independent", "ID": "Independent",
               "Democratic": "Democratic", "Republican": "Republican", "Independent": "Independent"}


def normalize_member(m: dict) -> dict:
    """Member-list item -> flat row (state abbreviation, House/Senate, two-digit district)."""
    terms = (m.get("terms") or {}).get("item") or []
    chamber = "Senate" if terms and "Senate" in terms[-1].get("chamber", "") else "House"
    district = m.get("district")
    party = m.get("partyName", "")
    return {
        "bioguide_id": m["bioguideId"], "name": m.get("name", ""), "chamber": chamber,
        "state": STATE_ABBR.get(m.get("state", ""), m.get("state", "")),
        "district": "" if chamber == "Senate" or district is None else f"{int(district):02d}",
        "party": PARTY_NAMES.get(party, party),
    }
