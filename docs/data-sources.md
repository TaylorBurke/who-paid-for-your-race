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

## Receipts: who funded the outside spenders (ticket #7)

Script: `scripts/gather/40_fec_receipts.py` (helpers in `scripts/wpfyr/fec_receipts.py`). Raw zips go to `$WPFYR_RAW_DIR/fec/2026/`, Parquet to `$WPFYR_RAW_DIR/fec/parquet/`. Snapshot date **2026-11-30**; refresh after the Dec 3 post-general reports with `--force`.

| File | Source | Used for |
|---|---|---|
| `indiv26.zip` (`itcont.txt`, 2.7 GB zipped) | `https://www.fec.gov/files/bulk-downloads/2026/indiv26.zip` | Itemized receipts from individuals, organisations and committee-type donors, as reported by the filing committee |
| `oth26.zip` (`itoth.txt`) | `https://www.fec.gov/files/bulk-downloads/2026/oth26.zip` | Committee-to-committee transactions, as reported by the filing committee |
| `webk26.zip` | `https://www.fec.gov/files/bulk-downloads/2026/webk26.zip` | PAC and party summary totals (receipts, individual and committee contributions, coverage end date). No FEC header file exists; the 27-column layout is pinned in `fec_receipts.py` |

Both big files are streamed out of the zip and filtered to the 962 Schedule E spender committees in `data/processed/ie_spender_committees.csv` by the first field (`CMTE_ID`, the *filing* committee) before parsing. Nothing is extracted. Outputs: `receipts_individual_2026.parquet`, `receipts_committee_2026.parquet`, `receipts_summary_2026.parquet`.

What is kept and flagged:

- Raw rows, as filed. Amendments and memo entries are not removed; `amendment_ind`, `filing_id`, `sub_id`, `transaction_id` and `memo_code` are kept so Epic 2 can dedupe. `is_memo` is true for memo code `X` (already counted in another line), `is_refund` for refund types (20Y, 22Y, 22Z, ...), and `in_cycle` for a transaction date in 2025-2026.
- Only money in or refunds of it. Rows that are the committee's own disbursements (24-series types) and conduit pass-throughs (24T, 24I) are dropped, because the recipient's own filing already carries them. Receipts seen only from the donor side (the other committee filed it, the spender did not) are not in this table.
- Donor fields for entity resolution: name, city, state, zip, employer, occupation, date, amount, transaction type, entity type, memo code and text, `other_id` (the donor committee id for committee donors), image number.

**Legal note.** Federal law (52 U.S.C. 30111(a)(4)) bars using individual contributor names and addresses taken from FEC reports to solicit contributions or for commercial purposes. The individual-level Parquet stays in the raw dir and is not committed. The published page must never present a list of individual donors that could be used for solicitation: show committee-level and aggregated figures, and name individuals only where the project's methodology allows it.

### Coverage check (top 50 outside spenders)

`data/processed/receipts_coverage_top50.csv` compares itemized receipts with the committee's reported total receipts (`webk`, cycle to date through `coverage_end`). The top 50 are the committees with the largest raw Schedule E totals, leaving out lines of $100 million or more. Unitemized receipts are not in any bulk file, so they are **implied**: reported individual contributions (`INDV_CONTRIB`) minus itemized rows from persons (individuals and organisations), floored at zero. The test is `unexplained` = reported total receipts - itemized - implied unitemized, and `pct_gap` = that over reported total receipts. `status` is `pass` at |pct_gap| <= 1%.

**The implied term is a weak spot.** It closes the individual side by construction, so it can also absorb itemized individual lines we are missing. And `INDV_CONTRIB` does not reliably include organisations: MAGA Inc. reports $0 there against $430M of itemized receipts, most of it from organisations. So the csv also has `pct_gap_itemized_only` = (total - itemized) / total, the gap with no implied term at all, an upper bound.

Results: bulk files and summary as of **2026-11-30**, API queried **2026-12-04**. In the csv, `pct_gap_bulk_only` and `status_bulk_only` are the bulk-only run, and `pct_gap` and `status` the final one.

| Step | Pass at 1% | Within 5% | Unexplained |
|---|---|---|---|
| Bulk files only | 15 of 50 | 24 | $596M of $3.84B (15.5%) |
| Bulk + API e-filings | **34 of 50** (68%) | 44 | $106M (2.8%) |
| Same, with no implied term (`pct_gap_itemized_only`) | 28 of 50 | | |

Six of the 34 pass only because of the implied term (itemized-only gap): `C00879510` America PAC (49.5%, $107M implied), `C00871368` Project 218 (37.7%), `C00573733` Security Is Strength PAC (20.8%), `C00894709` Pine Tree Results PAC (13.9%), `C00953588` Civic Renewal Fund (9.3%) and `C00811166` The Sentinel Action Fund (8.1%). Their receipts may really be small unitemized gifts, or itemized lines we are missing; this check cannot tell which. Treat donor shares for those six with care.

No committee is over-counted by more than 0.14%. The only negative gap is `C00744920` (CFFE PAC, −0.14%, −$33.5k), inside the 1% band. No transaction (committee, transaction id, amount, date) appears in both the bulk and the API rows.

One committee (type P, `C00853135`) has no summary row. The bulk-only misses were all shortfalls: lines missing because the summary counts e-filings that the bulk itemized files do not carry yet. `scripts/gather/41_fec_api_receipts.py` pulls those from the raw e-filing endpoint `/schedules/schedule_a/efile/` for committees that fail on bulk alone and have at most 25,000 lines (`--max-rows`; about 250 pages at 3.8 s a call, inside the API's hourly limit). It needs `FEC_API_KEY`, read only from the environment and never logged or stored; any `api_key=` in a message is redacted. Responses are cached per day under `$WPFYR_RAW_DIR/fec/api/` (`--refresh` bypasses the cache); totals and line counts are never cached.

**How bulk and API rows are merged** (`merge_sources` in `fec_receipts.py`). Transaction ids repeat across a committee's reports, so bulk rows are never deduplicated against each other (their `sub_id` is unique). The rules are:

1. **Superseded filings are dropped from both sources.** A filing is superseded when the API marks it as not the latest, when a later filing's amendment chain names it, or when a newer filing of the same report exists. The flags come from two places: every top-50 committee's filings list (`/committee/{id}/filings/`, forms F3, F3X and F3P), and the e-filed lines of the committees we pull. **A superseded original is dropped only when a filing of the same report is in our data** (`replaced_in_data`). When the amendment came after the bulk snapshot and was not pulled, the original is the only copy of those lines and stays in. Dropping them anyway took VoteVets from 27% to 55% short. On the 2026-12-04 run, the filings lists marked 115 filings superseded. Of the 90 whose replacement is in bulk, none had rows left in bulk (the FEC had already removed them), and 11 originals (2,165 bulk rows) stay in for lack of a replacement. Same report means same committee, form and coverage period. The API's own flags are not always consistent: on 2026-11-30, Club for Growth Action's May 2026 report had two filings (1999931 and 2004933) that both said "most recent", with chains naming only themselves. Counting both double-counted a $4.8M transfer and pushed the committee to -7.4%. The same-period rule fixes it, giving +1.7% on the same inputs, and no other committee changed.
2. **An API row is dropped when bulk has the same line of the same filing** (committee, transaction id, filing id). Bulk wins.
3. **A bulk filing is dropped when a newer API amendment replaced it but its chain does not say so.** That is, an API filing whose form is an amendment (report type ending in A) repeats at least one of the bulk filing's lines exactly (transaction id, amount and date), and its coverage period holds all of that filing's dates. Seen on the 2026-12-04 run: Jobs and Democracy PAC (`C00928374`) amended its April–June reports after the bulk snapshot. Counting the original and the amendment gave −21%; with the rule it is 0.0%. Six bulk filings matched; five were already superseded by chains.
4. **Safety nets.** An API row is dropped when bulk has the same transaction id in a newer filing, or when surviving bulk rows have the same transaction (id, amount and date). An API row with no transaction id is dropped when bulk carries its filing, and the rest are counted. On the 2026-12-04 run all of these dropped 0 rows, and no API row lacked a transaction id. The run prints how many rows each rule dropped.
5. **API rows count only from filings whose coverage ends on or before the committee's bulk summary coverage end.** Itemized rows and the reported total then cover the same period, even when the API is queried after new reports are filed.

The merged API rows go to `receipts_api_efile_2026.parquet` (`origin = api_efile`), and the superseded `(committee_id, filing_id)` pairs to `receipts_superseded_filings_2026.parquet`. Both are recorded in `data/manifest.json` with checksums. **Read receipts with `wpfyr.fec_receipts.load_receipts`, never by concatenating the Parquet files.** The bulk Parquet stays raw as filed and still contains superseded filings; `load_receipts` drops them. Bulk and API snapshots differ, so the csv has `snapshot_date_bulk` and `snapshot_date_api`.

Refunds are **not** netted. The summary's `INDV_CONTRIB` is gross: one committee's gross itemized persons equal `INDV_CONTRIB` exactly while a $600k refund sat separately in `INDV_REFUNDS`.

The 15 still over 1% (`status = fail` in the csv):

- **Three hybrid committees were not pulled:** `C00495028` HMP (18.8%, $55.4M), `C00418897` VoteVets (27.0%, $12.8M) and `C00580068` Progressive Turnout Project (11.2%, $5.7M). Their e-filing line counts (655k to 1.97M) are far beyond an API run. A bulk e-filing source would close them. They hold $74M of the $106M unexplained.
- **Two were pulled in full and are still short:** `C00633248` 314 Action Fund (21.6%, $5.6M, 23,136 lines) and `C00960997` Ready for the Fight (6.2%, $0.7M, 7,132 lines; its line count grew from 1,476 on 2026-11-30). Cause not proven: possibly lines in reports outside the summary period, or receipts that are not contributions.
- **Ten are 1% to 3.1% short** (for example `C00848440` 1.03%, `C00892471` MAGA Inc. 1.2%, `C00487470` Club for Growth Action 1.75%, `C00835959` Fairshake 3.1%). The remainder is probably receipts that are neither itemized contributions nor transfers (loans, offsets to operating expenses, other receipts), plus lines we cannot see. We did not break these down further and did not force them to match.
- Unitemized receipts stay implied (see above), so the individual side matches by construction; `pct_gap_itemized_only` shows how much rests on that.
