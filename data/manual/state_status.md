# state_status.csv: field dictionary, methodology, licenses

Hand-compiled "where your state stands" dataset for all 50 states plus DC. Facts are as of **2026-11-30** (`last_verified`). Ticket: #10 (1.7). Wording is neutral: the dataset records what legislatures, voters and courts did, not whether it is good policy.

## Field dictionary

| Field | Meaning |
|---|---|
| `state`, `state_name` | USPS code and name (DC included) |
| `amendment_resolution` | `legislature` (legislative resolution, memorial or letter asking Congress for an amendment on election spending), `ballot` (voters approved a ballot measure, binding or advisory, with that call), `both`, `none` (not on the trackers' lists), `unknown` |
| `amendment_resolution_year` | Year(s) of passage; `;`-separated if more than one |
| `amendment_resolution_source` | `;`-separated URLs |
| `corporate_powers` | State action to limit corporate election spending by redefining corporate powers (the Hawaii Act 11 / Montana I-194 approach). `enacted`: law passed, no pending court challenge. `passed_challenged`: passed and facing a pending lawsuit. `pending_bill`: bill or resolution introduced in the 2025-26 biennium (or formally announced for 2027) and not enacted; some have lapsed at adjournment. `planned_initiative`: an initiative has been filed or an organized signature effort announced. `none`: nothing found. `unknown`: could not determine. |
| `corporate_powers_detail` | Bill numbers, dates, litigation status |
| `corporate_powers_source` | `;`-separated URLs |
| `initiative_statute`, `initiative_constitutional` | Citizen initiative availability: `direct`, `indirect`, `direct_and_indirect`, `none`, `indirect_currently_invalid` |
| `initiative_source` | NCSL table URL |
| `legislature_next_session` | Month the next regular session starts (month-level, not verified against 2027 calendars; NCSL had not posted 2027 dates when checked) |
| `notes` | Caveats and conflicts |
| `last_verified` | Date checked |

Note: `corporate_powers` here treats Hawaii as `passed_challenged`, not `enacted`, because suits are pending. Neither law is blocked by a court as of the check date.

## Methodology

1. Amendment resolutions: Free Speech For People state-resolution table (23 states), reconciled to American Promise's count of 25 by adding Oklahoma and Idaho (2026). DC found separately (Public Citizen, 2013) and is not in the 25. Missouri (2026) did not pass.
2. Corporate powers: Moores Center "Corporate Power Reset" state tracker (data as of 2026-11-24), cross-checked on news and court pages for Hawaii, Montana, Oregon, Michigan, Tennessee and Colorado. Transparent Election Initiative's site could not be reached from the research environment.
3. Initiative availability: NCSL initiative table, spot-checked for Arkansas.
4. Research used web search and page fetches; page text was treated as data. Skills used: `data-journalism`.

States on no tracker list are `none`; that absence claim rests mainly on one tracker.

## Licenses and terms

Facts are not copyrightable; no text or tables are copied. Credit: Free Speech For People; American Promise; Moores Center for Corporate Power Reset (page states no license); NCSL; Public Citizen; Campaign Legal Center; Courthouse News; Daily Montanan; OPB; Tennessee Lookout; Ballotpedia; state legislature sites. Our own compilation is CC BY 4.0 per the repo license. Record these in `data/manifest.json` when the scaffolding lands.

## Low-confidence rows

- **HI, MT**: litigation moves fast; rulings may have occurred after 2026-11-30. Montana filing dates come partly from secondary summaries.
- **OR**: IP 2028-034 and dates come from a summary of news coverage; not checked on the Oregon Secretary of State site; the tracker says only "interest in 2027".
- **CO**: initiative filings found, but no confirmed 2028 plan or Transparent Election Initiative link.
- **WA**: 2028 initiative effort rests on the tracker alone.
- **TN**: bill announced, not filed.
- **MA**: only Senate passage is reported by FSFP; official history ambiguous.
- **CT, DE, MD, NY, UT**: counted by trackers, but the action was a letter, announcement or state-authority resolution rather than a standard Citizens United resolution.
- **WV**: passage date conflict (Apr 10 vs Apr 13, 2013).
- **IL, MS, AR**: initiative nuances (see notes).
- **All `legislature_next_session` values**: month-level only.
- **All `pending_bill` rows**: single-source (tracker) except MI and TN.

## Self-check: 10 random states re-verified from a second source

States drawn with Python `random.seed(20261130)`: WV, DC, OR, AR, MA, MI, ME, CO, TN, SC.

| State | Second source | Result |
|---|---|---|
| WV | LegiScan, Public Citizen | Confirmed; date conflict noted |
| DC | Public Citizen, Common Cause | **Correction:** DC Council resolution (2013) was missing; added |
| OR | OLIS, LegiScan | Confirmed HJM 6, adopted June 21 / July 1 2013 |
| AR | AR Secretary of State handbook, Ballotpedia | Confirmed direct statute and constitutional initiatives |
| MA | malegislature.gov, LegiScan | Ambiguous; flagged low confidence |
| MI | legislature.mi.gov | Confirmed SB 1085 introduced July 2 2026 |
| ME | Maine Legislature, news | Confirmed SP 548, Apr 30 2013 |
| CO | Ballotpedia, CO Secretary of State | Confirmed Amendment 65 (2012), about 74% yes |
| TN | Tennessee Lookout | **Correction:** announced bill for 2027; changed from `none` to `pending_bill` |
| SC | Search | No contrary evidence; stays `none` |
