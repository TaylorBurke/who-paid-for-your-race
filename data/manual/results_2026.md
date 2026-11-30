# 2026 congressional results and 120th Congress roster

Files: `results_2026.csv` (one row per candidate), `roster_120th.csv` (one row per seat).
Built by `scripts/gather/results_2026.py`; validated by `scripts/wpfyr/validate_results.py`
(`make validate`, `make test`).

**As of 2026-11-30.** The 120th Congress is sworn in on 2027-01-03, so the roster is the
*projected* membership (election winners plus senators not up), not a swearing-in record.
Refresh it after 2027-01-03.

> **License of this dataset:** because `results_2026.csv` is compiled from Wikipedia tables (CC BY-SA 4.0), it is distributed under **CC BY-SA 4.0**, not the repo's default CC BY 4.0, with attribution to Wikipedia contributors (pinned revisions below). `roster_120th.csv` uses the CC0 congress-legislators data plus the same Wikipedia pages, so it is also CC BY-SA 4.0.

## Sources and terms

| Source | Used for | Terms |
|---|---|---|
| Wikipedia, [2026 U.S. House elections](https://en.wikipedia.org/w/index.php?title=2026_United_States_House_of_Representatives_elections&oldid=1388912725) (rev. 1388912725, 2026-11-30 21:39 UTC) and [2026 U.S. Senate elections](https://en.wikipedia.org/w/index.php?title=2026_United_States_Senate_elections&oldid=1388899408) (rev. 1388899408, 2026-11-30 19:58 UTC) | Candidates, party, percent, winner marker for all 435 House and 35 Senate races; Senate vote counts | CC BY-SA 4.0. Retrieved through the MediaWiki raw endpoint (no scraping). The pages compile AP-called results (AP is the page's cited source for House calls, last updated Nov 27 per the page) and state data. The facts are public election results, but attribution to Wikipedia contributors applies and this file inherits that credit. |
| unitedstates/congress-legislators `legislators-current.csv` (snapshot last modified 2026-09-24) | Bioguide and FEC ids for people already in Congress | CC0 1.0 |

Not used: AP's site (terms forbid scraping), state canvass pages (not collected; see gaps),
MIT Election Data + Science Lab (2026 not checked as published; its House/Senate files lag
elections by months), FEC bulk files (ticket #5 owns those).

Raw files are in `$WPFYR_RAW_DIR/results/` with URL, time, SHA-256 and license in
`data/manifest.json`.

## Method

1. Download the two pinned Wikipedia revisions and the legislators CSV with `download()`.
2. Parse each race table. A winner is only marked when the source marks one (bold name or
   "Aye" check). Nothing is inferred from vote shares. A race with no marker is `uncalled`.
3. Louisiana's two runoff districts keep first-round percentages; the two finalists are
   `uncalled`, everyone else `N`.
4. Roster: House = the winner of each of the 435 seats; Senate = the 35 winners (33 regular
   plus the Florida and Ohio specials) plus the 65 senators not up in 2026.
5. Ids: a person is matched to legislators-current by state + surname + given name (with
   short-form aliases such as Bob/Robert; never surname alone, so successors who share a
   surname are not matched). `bioguide_id`/`fec_candidate_id` stay blank when there is no
   match or more than one FEC id of the right chamber.

## Column notes

- `office`: `House`, `Senate`, or `Senate-special` (Florida and Ohio, seats of class 3).
  `district`: two digits, `00` for at-large states (AK, DE, ND, SD, VT, WY), blank for Senate.
- `status`: `called` (the source reports a winner; we do not claim state certification),
  `runoff`, or `uncalled`. No row is marked `certified`: certification dates were not collected.
- `votes`: Senate only. The House page has percentages only; vote counts are blank.
- `vote_pct`: share of the vote as printed. Alaska is the final instant-runoff round.
  New York rows have no percentages in the source. Uncontested races have no percentage.
- `party`: DFL is recorded as Democratic. Third-party and independent labels are simplified.
- Roster `incoming`: `Y` if the person is not a member of that chamber in the Sept 2026
  snapshot (so a House member elected to the Senate is `Y` for the Senate). `next_election`:
  House 2028; Senate 2028 (class 3, including both specials), 2030 (class 1), 2032 (class 2).
  Roster `status`: `elected`, `holdover (not up in 2026)`, `runoff`, `uncalled`.

## Results summary

House (435): 259 Democratic, 173 Republican, 3 unresolved. Senate (100): 54 Democratic,
44 Republican, 2 Independent (Sanders, King; both caucus with the Democrats).
These match the totals printed on the source pages.

## Unresolved races and flags (not guessed)

- **LA-05**: runoff. Patricia Moore (D, 17.9%) vs Gabe Firment (R, 17.2%) advanced. Seat left blank in the roster.
- **LA-06**: runoff. Chauna Banks (D, 19.4%) vs Blake Miguez (R, 19.2%) advanced. Seat left blank. (Louisiana used a jungle primary this year after the *Louisiana v. Callais* decision; the runoff date is not stated in the source.)
- **MN-01**: uncalled, in a recount (Brad Finstad R, incumbent, vs Jake Johnson DFL). No percentages in the source. Seat left blank.
- **Minnesota and Tennessee Senate seats (class 1)**: Amy Klobuchar and Marsha Blackburn won the 2026 governor races. They are listed as senators because no resignation had occurred as of the as-of date; either seat may become a vacancy or appointment before or after 2027-01-03.
- No House seat is vacant on election day without a winner: FL-20 and TX-23 were vacant before the election but were filled by the November vote.
- Five House delegates (DC, GU, VI, AS, MP) are excluded; the 435 are the voting seats.

## Data gaps

- No state-certified canvass was collected, so no row is `certified`.
- House vote counts and some House percentages (all of New York) are blank.
- Several close races could still change on certification or recount.
- Wikipedia is the single compiled source; spot-checks against AP and state sites are still to do.
- Roster ids for 120th members who are new to Congress (and former members such as Colin Allred) are blank; the FEC candidate master file (#5) can fill FEC ids.
