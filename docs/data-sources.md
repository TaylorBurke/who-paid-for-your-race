# Data sources

Every third-party source is recorded here and, per file, in `data/manifest.json` (URL, retrieval time, bytes, SHA-256, license). Later tickets fill in the rows. "TBD" means not yet reviewed.

Raw files live in `$WPFYR_RAW_DIR` (default `data/raw/`, gitignored) and are fetched with `scripts/wpfyr/provenance.py:download()`.

| Source | What we use it for | License / terms | Ticket |
|---|---|---|---|
| [FEC bulk data](https://www.fec.gov/data/browse-data/?tab=bulk-data) | Independent expenditures (Schedule E), receipts (Schedule A), candidate and committee master files | U.S. government work, public domain (manifest license string: "Public domain (U.S. government work, FEC)"). FEC bars using contributor names/addresses for solicitation or commercial purposes (52 U.S.C. 30111(a)(4)); the master files carry committee and candidate addresses, which we do not use for that | #5 (master files) |
| [FEC API](https://api.open.fec.gov/developers/) | Same data via API; needs `FEC_API_KEY` | Same as FEC bulk data; api.data.gov terms apply | TBD |
| [Census relationship files](https://www.census.gov/geographies/reference-files/time-series/geo/relationship-files.html) | ZCTA-to-congressional-district crosswalk, redrawn-district maps | U.S. government work, public domain | TBD |
| Census 120th Congress block equivalency files, ZCTA-to-block relationship file, 2020 PL 94-171 block population, cartographic ZCTAs | Population-weighted ZIP crosswalk for the nine redrawn states (see below) | U.S. government work, public domain | #8 |
| [GeoNames US postal codes](https://download.geonames.org/export/zip/) | ZIP centroids, to map ZIPs without a same-named ZCTA (PO-box-only ZIPs) to a ZCTA | CC BY 4.0, credit GeoNames wherever ZIP lookups are shown | #8 |
| [Congress.gov API](https://api.congress.gov/) | Sponsors and cosponsors of amendment resolutions and the DISCLOSE Act; needs `CONGRESS_API_KEY` | Public domain (Library of Congress); api.data.gov terms apply | #11 |
| [American Promise](https://americanpromise.net/) | State resolution status | TBD, review terms before use | TBD |
| [Free Speech For People](https://freespeechforpeople.org/state-resolutions-support-amending-constitution/) | State resolution status | TBD, review terms before use | TBD |
| [Ballotpedia](https://ballotpedia.org/) | State initiative rules, ballot measures | TBD (CC BY-SA on much content; verify per page) | TBD |
| [NCSL](https://www.ncsl.org/) | State policy status | TBD, review terms before use | TBD |
| State legislature sites / [LegiScan](https://legiscan.com/) | Corporate-powers laws and bills; needs `LEGISCAN_API_KEY` | TBD, review LegiScan API terms | TBD |
| [OpenSecrets](https://www.opensecrets.org/) | Cross-check only, with attribution | Restrictive terms; do not bulk download or republish | TBD |
| [Public Citizen](https://www.citizen.org/) | Cross-check only, with attribution | TBD, credit and link | TBD |

## FEC master files (ticket #5)

`scripts/gather/10_fec_masters.py` downloads the 2025-2026 cycle files from `https://www.fec.gov/files/bulk-downloads/2026/` (no API key), the header CSVs from `.../bulk-downloads/data_dictionaries/`, and writes typed Parquet to `$WPFYR_RAW_DIR/fec/parquet/<table>.parquet`. The zips are refreshed nightly by the FEC, so row counts drift; `data/manifest.json` records the checksum of the copy we used. 100-row samples are in `data/processed/samples/fec_<table>_sample.csv`. Parsing logic is in `scripts/wpfyr/fec_masters.py`.

Files are pipe-delimited with no header row. A field-count mismatch aborts the parse. Empty fields become null, all columns are text except the `weball`/`webl` money, percent and date columns.

| Table | File | Grain | Columns | Rows (2026-11-30) |
|---|---|---|---|---|
| `cn` | candidate master | one row per candidate ID | CAND_ID, CAND_NAME, CAND_PTY_AFFILIATION, CAND_ELECTION_YR, CAND_OFFICE_ST, CAND_OFFICE (H/S/P), CAND_OFFICE_DISTRICT, CAND_ICI (I/C/O), CAND_STATUS, CAND_PCC (principal campaign committee), CAND_ST1, CAND_ST2, CAND_CITY, CAND_ST, CAND_ZIP | 8,964 |
| `cm` | committee master | one row per committee ID | CMTE_ID, CMTE_NM, TRES_NM, CMTE_ST1, CMTE_ST2, CMTE_CITY, CMTE_ST, CMTE_ZIP, CMTE_DSGN, CMTE_TP, CMTE_PTY_AFFILIATION, CMTE_FILING_FREQ, ORG_TP, CONNECTED_ORG_NM, CAND_ID | 21,133 |
| `ccl` | candidate-committee linkage | one row per candidate, committee and election year | CAND_ID, CAND_ELECTION_YR, FEC_ELECTION_YR, CMTE_ID, CMTE_TP, CMTE_DSGN, LINKAGE_ID | 8,448 |
| `weball` | candidate financial summary, all candidates | one row per candidate ID | CAND_ID, CAND_NAME, CAND_ICI, PTY_CD, CAND_PTY_AFFILIATION, TTL_RECEIPTS, TRANS_FROM_AUTH, TTL_DISB, TRANS_TO_AUTH, COH_BOP, COH_COP, CAND_CONTRIB, CAND_LOANS, OTHER_LOANS, CAND_LOAN_REPAY, OTHER_LOAN_REPAY, DEBTS_OWED_BY, TTL_INDIV_CONTRIB, CAND_OFFICE_ST, CAND_OFFICE_DISTRICT, SPEC_ELECTION, PRIM_ELECTION, RUN_ELECTION, GEN_ELECTION, GEN_ELECTION_PERCENT, OTHER_POL_CMTE_CONTRIB, POL_PTY_CONTRIB, CVG_END_DT, INDIV_REFUNDS, CMTE_REFUNDS | 4,374 |
| `webl` | same layout, current House and Senate campaigns only (no presidential) | one row per candidate ID | as `weball` | 3,029 |

Notes and caveats:

- The FEC publishes header files for `cn`, `cm` and `ccl` only. The `weball`/`webl` header has no FEC file, so the 30 names are pinned in `scripts/wpfyr/fec_masters.py`, taken from the FEC candidate summary file description and checked against the data (row 1 reconciles: field 18 is individual contributions, field 28 is the coverage end date). The FEC description page lists a longer, differently ordered column set than the files contain; we follow the files.
- Joins: `cn.CAND_ID` = `weball.CAND_ID` = `ccl.CAND_ID`; `cm.CMTE_ID` = `ccl.CMTE_ID`; `cn.CAND_PCC` is a `cm.CMTE_ID`. `cm.CAND_ID` is set only for committees tied to one candidate. IDs are unique in `cn`, `cm` and the summary files.
- `cn` is not limited to 2026: `CAND_ELECTION_YR` ranges widely, including implausible future years from filer typos. Filter on `ccl.FEC_ELECTION_YR = 2026` or `CAND_ELECTION_YR = 2026`; `ccl.CAND_ELECTION_YR` also varies (2022 and other years appear for candidates linked in the 2026 file). `CAND_ICI`: I incumbent, C challenger, O open seat. `CAND_STATUS`: C statutory candidate, F future candidate, N not yet a statutory candidate, P prior candidate.
- `CAND_OFFICE_DISTRICT` is `00` for at-large House seats and for Senate and presidential candidates.
- `cm.CMTE_TP` is null for 11 committees and `CMTE_PTY_AFFILIATION` for most committees.
- A candidate can have several committees in `ccl`; the principal campaign committee has `CMTE_DSGN = P`.
- Candidate summary totals run from January 1 of the year before the election through `CVG_END_DT`, so they are not comparable across candidates with different coverage dates.

### Committee type codes (`CMTE_TP`)

Counts are from the `cm` file above. The ones this project needs:

| Code | Meaning | Rows | Use here |
|---|---|---|---|
| `O` | Independent-expenditure-only committee ("super PAC") | 2,686 | Core outside spenders |
| `U` | Single-candidate independent expenditure committee | 77 | Outside spenders tied to one candidate |
| `V` | Hybrid PAC with a non-contribution account, non-qualified | 952 | Outside spenders; also give to candidates |
| `W` | Hybrid PAC with a non-contribution account, qualified | 175 | Same as `V` |
| `I` | Independent expenditure filer that is not a committee (individuals, groups, corporations filing Form 5 or 24/48-hour reports) | 929 | Outside spenders, no committee structure |
| `X` | Party committee, non-qualified | 396 | Party spending; party affiliation in `CMTE_PTY_AFFILIATION` |
| `Y` | Party committee, qualified | 234 | Same as `X` |
| `Z` | National party non-federal account | 0 in this file | Historical |

Other codes in the file: `C` communication cost filer (114), `E` electioneering communication filer (128), `H` House campaign committee (5,778), `S` Senate campaign committee (1,118), `P` presidential campaign committee (1,500), `N` PAC, non-qualified (3,734), `Q` PAC, qualified (3,301). `D` (delegate committee) and `Z` (national party non-federal account) appear in FEC's code list but not in this file. Code meanings follow the FEC committee type list; confirm one against it before relying on a rare code.

Committee designation (`CMTE_DSGN`): A authorized by a candidate, B lobbyist/registrant PAC, D leadership PAC, J joint fundraiser, P principal campaign committee, U unauthorized.

## Independent expenditures and electioneering (ticket #6)

Script: `scripts/gather/20_fec_independent_expenditures.py`. Raw files go to `$WPFYR_RAW_DIR/fec/ie/`, Parquet to `$WPFYR_RAW_DIR/fec/parquet/` (`independent_expenditures_2026.parquet`, `electioneering_2026.parquet`).

| File | Source | Notes |
|---|---|---|
| `independent_expenditure_2026.csv` | `https://www.fec.gov/files/bulk-downloads/2026/independent_expenditure_2026.csv` | Schedule E. Raw: 24/48-hour reports, later periodic reports and amendments are all kept. Dedupe in Epic 2 with `filing_id`, `amendment_ind`, `prev_filing_id`, `transaction_id`. |
| `ElectioneeringComm_2026.csv` | `https://www.fec.gov/files/bulk-downloads/2026/ElectioneeringComm_2026.csv` | Electioneering communications. `reported_amount` is the full cost of a communication, repeated per named candidate; `amount` is the per-candidate share (`candidate_share`), so totals do not double count. |
| [Wikipedia: 2026 House](https://en.wikipedia.org/wiki/2026_United_States_House_of_Representatives_elections) and [Senate](https://en.wikipedia.org/wiki/2026_United_States_Senate_elections) election pages (pinned revisions) | Race-by-race 2026 results, compiled from AP and state officials; pointer only | CC BY-SA 4.0; underlying results are AP-called and state-certified public facts. See `data/manual/results_2026.md` | #9 |
| [unitedstates/congress-legislators](https://github.com/unitedstates/congress-legislators) | Bioguide and FEC ids of current members | CC0 1.0 | #9 |

**Snapshot date: 2026-11-30.** Post-general reports are due **Dec 3, 2026**, and late filings and amendments keep arriving after that, so this snapshot is incomplete. Refresh after Dec 3 with `python scripts/gather/20_fec_independent_expenditures.py --force`; every output carries a `snapshot_date` column.

Gaps, to close once `FEC_API_KEY` exists (DEMO_KEY allows only about 10 requests per hour, not enough):

- The bulk Schedule E file has no filing form, report type or memo code. The Parquet has `filing_form`, `report_type` and `memo_code` columns, all null for now. They come from API `/schedules/schedule_e/`.
- Party coordinated expenditures (Schedule F) have no 2026 bulk file; they need API `/schedules/schedule_f/`. Not fetched yet.
- Bad filings exist in the raw file (for example amounts of $1,000,000,000 and $9,000,000,000 from spoof-named filers). They are kept in raw data. The logged totals include a column that leaves out rows of $100 million or more, for information only; even that is not cleaned. Epic 2 decides what to exclude.

Outputs committed in `data/processed/`: `ie_spender_committees.csv` (distinct Schedule E spender committee ids, input to ticket #7) and `ie_raw_totals_by_office.csv`.

## ZIP to district crosswalk (`data/processed/zip_district.csv`)

Built by `scripts/gather/30_zip_district.py`. Columns: `zip, zcta, state, district, pop_share, method, map_vintage, zip_match`. `pop_share` is the share of the ZCTA's population in that district (a ZIP spanning two districts has two rows summing to 1). District `00` is at-large, `98` is the nonvoting delegate seat (D.C., Puerto Rico).

| `method` | Where | Weight |
|---|---|---|
| `census_rel` | 41 states, D.C., Puerto Rico with unchanged maps | Land area of the district-ZCTA overlap from the Census 119th CD-to-ZCTA relationship file. **Area, not population**: Census 2020 relationship files carry no population counts |
| `computed_pop` | Every ZCTA that touches one of the nine redrawn states, including the out-of-state part | 2020 block population (PL 94-171) summed over blocks, with each block's district taken from the Census 120th Congress block equivalency file |
| `computed_area` | 55 rows for ZCTAs whose total population is zero | Block land area |

Map vintages (`map_vintage`): `120th` = the 2026-election map where it changed (AL, CA, FL, LA, NC, OH, TN, TX, UT), `119th` = the 2024 map, unchanged for 2026 everywhere else. Details and sources in [district-maps-2026.md](district-maps-2026.md).

**ZIP to ZCTA.** USPS ZIPs are delivery routes; ZCTAs are Census polygons approximating them. About 33.6k ZIPs share a code with a ZCTA (`zip_match = zcta_equal`). PO-box-only and unique-organization ZIPs have no ZCTA: we place the ZIP's GeoNames centroid in a ZCTA polygon (`point_in_zcta`, ~7.3k ZIPs) or, if the centroid falls in no polygon, take the nearest ZCTA within 50 km (`nearest_zcta`, 96 ZIPs). Their `pop_share` is the host ZCTA's. About 500 GeoNames ZIPs get no row (military APO/FPO, most territories, ZIPs with no ZCTA within 50 km). We chose this over the HUD-USPS crosswalk (needs a login/API token and has its own terms) and the old UDS Mapper crosswalk (site offline, license unstated). Limitation: a point-in-polygon ZIP is a best guess, and ZIPs that cover a large area with a centroid near a district line may really span more districts than shown.

**Slivers.** Overlaps are not trimmed. Roughly 1.4k rows have `pop_share` under 1%, often boundary slivers; the page should consider a threshold (for example 5%) before saying "your ZIP spans 2 districts".

## Congressional positions (ticket #11)

`scripts/gather/50_congress_positions.py` reads `data/manual/congress_bills.yaml` (the 119th Congress bills we track) and queries the [Congress.gov API](https://api.congress.gov/) for each bill's detail, cosponsors (with dates and withdrawals) and actions (recorded votes), plus the current 119th member list. Outputs, all in `data/processed/`:

- `member_positions.csv`: one row per member of `data/manual/roster_120th.csv` plus every current 119th member not in it (`in_roster_120th` = N). Columns: `bioguide_id, name, chamber, state, district, party`, `amendment` and `disclose` (each `sponsor`, `cosponsor`, `no_record` or `not_in_119th`), `bill_ids`, `source_urls`, `withdrawn_bill_ids`, `in_roster_120th`.
- `bill_cosponsors.csv`: every sponsor and cosponsor record with dates, original-cosponsor flag and withdrawal date.
- `bill_votes.csv`: recorded roll-call votes on the tracked bills. It has a header only: none of the bills has had a floor vote (all sit in committee).

**Terms.** Congress.gov data is a U.S. government work in the public domain. The API needs a free key from api.data.gov, passed in `CONGRESS_API_KEY` (never committed, logged or written to the manifest; manifest URLs have the key removed). The limit is about 5,000 requests per hour; the script caches every response under `$WPFYR_RAW_DIR/congress/` and a full run makes roughly 40 requests. The script skips with a notice when the key is missing and a previous output exists.

**Status rules.** `sponsor` beats `cosponsor` beats `no_record`, per group. A withdrawn cosponsorship counts as `no_record` and is listed in `withdrawn_bill_ids` (none exist on the current bills). `bill_ids`/`source_urls` list only the bills where the member has a record; `no_record` means absent from the sponsor and cosponsor lists of every bill in the group as of the retrieval date in `data/manifest.json`. A roster member with no bioguide id is matched to a current 119th member only on same chamber, state, surname and (House) district; otherwise `not_in_119th`. Cosponsorship is a public signal of support, not a vote, and not having cosponsored is not opposition.

**How the bills were found.** The API has no text search, so we listed every H.J.Res., S.J.Res., H.R. and S. measure of the 119th Congress and read the titles and policy areas of those matching amendment, election, campaign, corporate, spending or DISCLOSE terms. Included: amendment resolutions H.J.Res. 54 (natural persons only; a corporate-personhood approach, flagged for owner review), 119, 121, 122, 191, 221 and S.J.Res. 43, 78; DISCLOSE Act H.R. 7802 and S. 3991. Excluded: H.R. 1999 "Disclose GIFT Act" (foreign gifts to universities). Resolutions the keyword filter did not catch could exist; re-check the lists at each refresh.

**Refresh plan for January 2027.** Bills die at the end of the 119th Congress (3 January 2027) and the same ideas return with new numbers in the 120th. When it convenes:
1. Re-run the listing (`/v3/bill/120/hjres`, `/sjres`, `/hr`, `/s`) and find the successors by title (DISCLOSE Act of 2027, the Democracy for All and Citizens Over Corporations amendments, and others). Add them to `congress_bills.yaml` with `congress: 120` and keep the 119th bills in a second group so history stays visible.
2. Make the roster the swearing-in list: fill in `bioguide_id` for the new members (the Congress.gov member list for the 120th gives them) and change `members_119` to `member/congress/120`.
3. Expect empty cosponsor lists at first (bills are introduced over weeks); show `no_record` as "none yet" until the lists fill in. Re-run weekly through February, then monthly. Run with `--refresh` so cached bill details are re-fetched.
4. Update `data/manual/actions.yaml` references to S. 3991 and the September 2025 amendment.
