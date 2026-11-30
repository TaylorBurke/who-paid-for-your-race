"""Parse the per-race tables of the Wikipedia 2026 House/Senate election pages.

Wikipedia is a pointer and a compilation of AP-called results: the parser only
reads what the page says (names, party, percent, bold/Aye winner marker) and
never infers a winner. Races with no winner marker are reported as uncalled.
"""
from __future__ import annotations

import re

CAND_RE = re.compile(
    r"^[*|]\s*\{\{\s*Party stripe\s*\|[^}]*\}\}\s*(?P<mark>\{\{\s*(?:aye|mby)\s*\}\})?\s*(?P<body>.+)$",
    re.I,
)
TAIL_RE = re.compile(r"^(?P<name>.*?)\s*\((?P<party>[^()]*(?:\([^()]*\)[^()]*)*)\)\s*(?P<pct>[\d.]+%)?\s*(?:<ref.*)?$")


def clean_name(s: str) -> str:
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"<ref[^>]*?(?:/>|>.*?</ref>)", "", s)
    s = s.replace("'''", "").replace("''", "")
    s = re.sub(r"\{\{[^}]*\}\}", "", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_candidates(block: str) -> tuple[list[dict], str]:
    """Return (candidates, stage). Uses final stage (instant runoff) if present.

    stage is 'final', 'runoff_pending' (a Runoff: header with unlabeled
    candidates) or 'none'.
    """
    lines = block.splitlines()
    cands: list[dict] = []
    stage = "final"
    for ln in lines:
        low = ln.lower()
        if ("instant runoff" in low or "instant-runoff" in low) and "small" in low:
            cands = []  # discard first round, keep the instant-runoff round
            continue
        if ("'''runoff:'''" in low or "runoff:" in low) and "small" in low:
            stage = "runoff_pending"
            continue
        m = CAND_RE.match(ln.strip())
        if not m:
            continue
        body = re.sub(r"\{\{\s*efn[^{}]*\}\}", "", m.group("body"))
        body = re.sub(r"''\s*Uncontested\s*''", "", body, flags=re.I).rstrip("}").strip()
        bold = body.startswith("'''")
        t = TAIL_RE.match(body.replace("'''", ""))
        if not t:
            continue
        name = clean_name(t.group("name"))
        if stage == "runoff_pending":
            # runoff entrants: already listed with percentages in first round
            cands.append({"name": name, "party": t.group("party"), "pct": "", "winner": False, "runoff": True})
            continue
        cands.append({
            "name": name,
            "party": t.group("party").strip(),
            "pct": (t.group("pct") or "").rstrip("%"),
            "winner": bool(m.group("mark") and "aye" in m.group("mark").lower()) or bold,
            "runoff": False,
        })
    return cands, stage
