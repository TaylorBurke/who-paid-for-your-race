# Data contract for the page

Status: **draft for review** by the owner of the Epic 3 race card (#29) and map (#31) tickets. Ticket #14.

This is the JSON the page loads. Epic 2 builds it into `site/data/`; Epic 3 reads only these files. The machine-readable version is in [`schema/`](../schema) (JSON Schema 2020-12). Synthetic examples of every file type are in [`schema/examples/`](../schema/examples), written by `scripts/qa/contract_examples.py`. `make validate` checks `site/data/` against the schemas, the size budgets, and the cross-file rules (`scripts/wpfyr/contract.py`).

## Files

| File | Loaded | Holds | Gzipped budget |
|---|---|---|---|
| `national.json` | On first paint | Headline facts, concentration figures and the 515 unit chart, the state map rows, the action library | 50 KB |
| `zip/<first 3 digits>.json` | After a ZIP is typed | Every ZIP in the shard, with its districts and population shares | 30 KB |
| `states/<ST>.json` | After the ZIP lookup | State status, the one primary action, senators, the state's Senate race ids, its districts | 20 KB |
| `races/<race_id>.json` | After the ZIP lookup (the House race and the state's Senate races) | One race card: candidates, results, outside spending, top spenders, estimated donors behind them, the dark money flow | 20 KB |

A ZIP lookup costs one shard, one state file and one to three race files.

**Change from the ticket** (owner decision, 2026-12-04): race cards are `races/<race_id>.json` for both chambers, not `districts/<ST>-<NN>.json`. Senate races need the same card, and a state can have two in 2026 (Florida and Ohio have specials), so one shape serves both.

### Measured sizes

| File | Gzipped |
|---|---|
| Largest real ZIP shard built from `data/processed/zip_district.csv` (913 shards, prefix 770) | 0.8 KB |
| Example Senate race padded past anything real (12 candidates, 10 spenders, 16-node flow) | 2.4 KB |
| Example national file (3 states, small action library) | 1.6 KB |

The budgets have a lot of headroom. The real `national.json` will be bigger (51 states, the full `actions.yaml`, about 20 headline facts) but should stay well under 50 KB. The validator checks every real file against its budget.

## Ids

| Thing | Format | Examples |
|---|---|---|
| State | USPS code | `OK`, `DC` |
| House district | two digits; `00` for at-large states; `98` for DC and the territories (no voting member; the Census crosswalk's code) | `01`, `00`, `98` |
| Race id | House `<ST>-<NN>`; Senate `<ST>-S<class>` | `OK-01`, `WY-00`, `OK-S2`, `OH-S3` (special) |
| Candidate key | FEC candidate id, or `x-<slug>` when there is none | `H6OK01123`, `x-jane-doe` |
| Committee | FEC committee id | `C00571703` |
| Source | snake_case key of `meta.sources` | `fec_bulk` |
| Method | `<name>@<version>`, key of `meta.methods` | `pro_rata_receipts@1.0` |

## Conventions

- **Money** is whole US dollars (integers). It is negative only where refunds outweigh spending. Shares are numbers from 0 to 1. Dates are ISO `YYYY-MM-DD`.
- **Every file has `meta`:**
  - `schema_version`: currently `1.0`. A minor version adds optional fields; anything else is a major version.
  - `generated_at`.
  - `data_as_of`: the snapshot date of each input (FEC bulk, FEC API, results, state status). The page shows these.
  - `sources`: name, URL, retrieval date and license for every source the file uses.
  - `methods`: name, version and methodology-page anchor for every estimate method.
- **Every number has a source.** Fields named `source`, `results_source` and `us_adults_source` hold source ids. The validator fails a file that cites an id missing from its own `meta.sources`. Third-party licenses travel with the source entry, so the footer can credit them. For example, results are CC BY-SA 4.0 from Wikipedia.
- **Estimates carry a mark.** Any derived figure is `{"value": ..., "estimate": true, "method": "<id>"}` (`estimate_usd`, `estimate_share`). The UI must show an "estimate" badge linking to `methodology_url`. A plain number is reported data, not an estimate. Headline facts carry `kind`:
  - `tally`: money already reported;
  - `projection`: a forecast of the full cycle (the $11.9 billion figure is one);
  - `estimate`: our derived number, which then also needs `method`.
- **Nonpartisan by construction:**
  - Candidates carry `party` as recorded and a `party_group` of `D`, `R` or `other`. The page uses `party_group` only to pick colour slots and layout, and treats D and R the same.
  - National figures split by party come as one entry for each of the three groups, always all three, with the same fields.
  - Spending is `support` and `oppose` per candidate, never "pro-D" or "anti-R".
- **Spending categories stay separate:**
  - independent expenditures (with support/oppose);
  - electioneering communications (the per-candidate share; filings have no support/oppose);
  - party coordinated spending.

  The data never adds them together. A UI total must be labelled as one.
- **Unknown is null, never zero.** Examples: `vote_pct` for uncontested races and New York House rows, `votes` for House races, `winner` during a runoff, `own_committee` when there is no principal committee, `incumbent` when we don't know.
- **No personal detail beyond what the card needs** (owner decision, 2026-12-04):
  - A named donor shows as filed with type, state and an estimated amount.
  - No street, ZIP, employer or occupation.
  - At most 5 per race, and only donors with an estimated $10,000 or more behind that race.
  - Individual-level receipts stay out of git (see `docs/data-sources.md`).
  - Federal law (52 U.S.C. 30111(a)(4)) bars using contributor names from FEC reports to solicit contributions or for commercial purposes. The page must say so wherever donor names appear (#29, #38).
  - `make validate` enforces the 5-donor cap and the $10,000 floor, and rejects any extra donor fields.

## `national.json`

| Field | Meaning |
|---|---|
| `headline[]` | Facts from `data/manual/headline_facts.yaml` that the page shows: `id`, our `label`, `value`, `unit`, `kind`, `as_of`, `source` (+ `method` for estimates). |
| `concentration` | Our own figures (#18). Super PACs are FEC committee types O, U, V and W. The denominator, `super_pac_receipts`, is total *reported* receipts (FEC summary), not just itemized. Fields: `from_1m_donors` (amount, share, donor count), `itemized_donor_count`, `top_donor_shares` (top 10/50/100), `single_donor_majority_pacs`, `undisclosed_share` (estimate), `by_party_group[]`, and `comparison[]` (how and why we differ from published figures such as Public Citizen's 515). |
| `unit_chart` | For #27: `mark_usd` per mark, `marks_total`, `marks_from_1m_donors`, `donors_1m`, `donors_all`, `us_adults` (Census, with source) for the honest-scale step, and `text`, the key sentence for screen readers. |
| `states[]` | 51 rows for the map (#31): `st`, `name`, `amendment_resolution`, `corporate_powers`, `initiative` (bool), and `tile` [column, row] for a tile grid. |
| `state_status_last_verified` | For the map legend. |
| `actions` | From `data/manual/actions.yaml` after owner sign-off: `organizations[]`, `library` (action id to title, why, how, org ids, official link types), `talking_points[]` with sources. |
| `zip_shard_digits` | Always 3. |

## `zip/<prefix>.json`

```json
{"meta": {...}, "prefix": "741",
 "zips": {"74103": [{"st": "OK", "d": "01", "share": 0.97}, {"st": "OK", "d": "03", "share": 0.03}]}}
```

Each ZIP's districts are sorted by `share`, largest first, and rounded to 3 decimals, with a floor of 0.001.
- **Slivers are kept.** About 1.4k overlaps are under 1%. The page picks a display threshold (for example 5%) before saying "your ZIP spans 2 districts".
- **Order and sums:** the validator checks that each ZIP's districts are sorted by share and that its shares sum to 1 (±0.02 after rounding).
- **DC** appears as `{"st": "DC", "d": "98"}`, the crosswalk's code for no voting member. The page reads `voting_members: false` from `states/DC.json`.
- **Territories** (PR, GU and so on) carry `"territory": true` and district `98`, and the page shows a friendly out-of-scope message.
- **Every ZIP resolves:** each entry for a voting state must point at an existing `races/<ST>-<NN>.json`.
- **Unknown ZIPs:** a ZIP missing from its shard is unknown to the crosswalk, and the page says so. 40,993 ZIPs are covered; 7,384 span more than one district.

## `states/<ST>.json`

| Field | Meaning |
|---|---|
| `voting_members` | False for DC (delegate only, no senators). The page shows a note instead of Senate races. |
| `status` | The full `state_status.csv` row: `amendment_resolution` (`none`, `legislature`, `ballot`, `both`), `corporate_powers` (`none`, `pending_bill`, `planned_initiative`, `passed_challenged`, `enacted`, `unknown`), `initiative_statute`, `initiative_constitutional`, `legislature_next_session`, `notes`, `sources`, `last_verified`. |
| `action` | `situation` key (`corporate_powers\|amendment_resolution\|initiative`), exactly one `primary` action id and ordered `secondary` ids, resolved with the `actions.md` decision table. |
| `senators[]` | The two senators of the 120th Congress (projected until 2027-01-03). Empty for DC. |
| `senate_races[]` | Race ids of this state's 2026 Senate races: 0, 1 or 2. |
| `districts[]` | Every House district: `race_id`, `district`, `at_large`, `member` (null while uncalled or in a runoff), and `outside_total` for sorting. Empty for DC. |

**Members:** `name`, `party`, `party_group`, `chamber`, `district`, `bioguide_id`, `incoming`, `next_election`, `status` and `positions`.
- **`status`:**
  - `elected`;
  - `continuing` (the roster calls this "holdover");
  - `pending_runoff`;
  - `uncalled`.
- **`positions`:** `amendment` and `disclose` take `sponsor`, `cosponsor`, `undecided`, `no_record` or `not_in_119th`, from `member_positions.csv`. `no_record` means no sponsorship was found, *not* opposition. Also `amendment_scopes` (`election_spending`, `natural_persons_only`) and `bill_ids`.
- **`contact_url`:** the official contact page, or null until we have it.

## `races/<race_id>.json`

| Field | Meaning |
|---|---|
| `race` | `id`, `chamber`, `st`, `district` (null for Senate), `seat_class` (null for House), `special`, `at_large`, `status` (`called`, `runoff`, `uncalled`; `called` means the source reports a winner, not certification), `runoff_date`, `results_as_of`, `results_source`. |
| `flags[]` | States the card must handle out loud, listed after this table. |
| `candidates[]` | `key`, `name`, `party`, `party_group`, `incumbent`, `winner`, `advances_to_runoff`, `vote_pct` (as printed), `votes` (Senate only), `outside` (`independent_expenditures` {support, oppose}, `electioneering`, `party_coordinated`) and `own_committee` (receipts, disbursements, coverage end, source; for scale). |
| `totals` | Race totals by category, `spender_count`, `source`. |
| `spenders[]` | Top 10 by independent expenditures in this race: committee id, name, FEC type code, `total`, `by_candidate[]` {key, support, oppose}, and `undisclosed_share` (estimate; null when receipts were not analysed). |
| `donors_behind` | Null exactly when independent expenditures and electioneering are both zero (party coordinated money alone gets no donor estimate). Otherwise the #17 estimate, described below. |

The `flags[]` values:
- `no_outside_spending`: say so; it is a finding.
- `uncontested`.
- `runoff_pending`.
- `uncalled`.
- `no_vote_counts`: House rows have percentages only.
- `estimate_incomplete`: set exactly when `unexplained` + `not_analysed` in the breakdown exceed 0.10.

### `donors_behind`, the estimate

- **The denominator (`base`)** is the race's independent expenditures plus electioneering.
- **The method:** each committee's spending in the race is split by its donors' shares of that committee's **total reported receipts**. Money that is not itemized therefore stays visible as its own bucket instead of being spread over the named donors.
- **`breakdown`** (shares of `base`, all estimates, summing to 1):

| Bucket | Meaning |
|---|---|
| `itemized_donors` | Traced to itemized donors (after following PAC-to-PAC transfers, #16) |
| `unitemized` | Gifts under the $200 itemization threshold |
| `undisclosed` | Through donors that do not disclose their own funders (pass-throughs); drawn as "unknown source" |
| `unexplained` | Reported receipts we could not match to itemized lines (the receipts coverage gap, #7) |
| `not_analysed` | Spending by committees whose receipts we did not pull (for example the four hybrid PACs too large for the API pull in #7) |

The bucket fields exist because of what the data allows. The top-50 spenders' itemized receipts explain all but about 3% of their reported totals, and four large hybrid PACs were not pulled. A card that hid this would overstate what we know.

The other fields:
- `from_1m_donors_share`: an estimate.
- `top[]`: at most 5 entries: `name`, `type`, `state`, `discloses_donors`, `amount` (estimate) and `via` (committee ids).
- `flow`: at most 16 nodes plus links with estimated amounts, and a `text` alternative, for the dark money flow (#30). The rest is grouped as `other`.

Donor `type` takes `individual`, `corporation`, `llc`, `union`, `trade_association`, `nonprofit_501c4`, `nonprofit_501c6`, `other_nonprofit`, `pac`, `party` or `unknown`.

## Edge cases and where they live

| Case | Handling |
|---|---|
| No outside spending | `flags` has `no_outside_spending`, `totals` are 0, `donors_behind` is null (example `ZZ-01`) |
| Party coordinated money only | No `no_outside_spending` flag, `donors_behind` null |
| Uncontested | One candidate, `vote_pct` null, `uncontested` flag (example `ZZ-03`) |
| Runoff pending (Louisiana, Dec 12) | `status: runoff`, `runoff_date`, finalists have `advances_to_runoff` and `winner: null`, district `member` null (example `ZZ-02`) |
| At-large state | District `00`, `at_large: true` (example `YY-00`) |
| Two Senate races | Two ids in `senate_races` (FL, OH) |
| DC | `voting_members: false`, no senators, no districts; ZIPs map to `DC` district `98` (example state `XX`) |
| Territories | Only in ZIP shards, with `territory: true` and district `98` |
| Spending we could not attribute | `donors_behind.breakdown` buckets plus `estimate_incomplete` |

## Checks (`make validate`)

`scripts/wpfyr/contract.py` fails when:
- a file does not match its schema (unknown fields are errors, so the shape cannot drift silently);
- a file is over its gzipped budget;
- a cited source id or method id is not in the file's `meta`;
- a URL field is not `https://` (or, for `methodology_url`, a site-relative path), or `generated_at` is not an ISO date-time;
- a race id or state code does not match its file name, or a ZIP is under the wrong shard;
- a race's `st`, `chamber`, `district`, `seat_class` or `at_large` disagree with its id, or a state lists a race of another state or chamber;
- `donors_behind` is null when there is spending (or set when there is none), a named donor is under $10,000, or `estimate_incomplete` disagrees with the breakdown;
- a ZIP's districts are unsorted or their shares do not sum to 1, a ZIP points at a missing state or race file, or a place with no voting member is not district `98`;
- a spender points at a candidate key not in the file, or a flow link points at an unknown node;
- the `donors_behind.breakdown` shares do not sum to 1 (±0.01);
- the `no_outside_spending` flag disagrees with the totals;
- a state lists a race with no race file, or an action missing from the library;
- a state file is not in `national.json`;
- a file in `site/data/` carries `meta.example` (the synthetic examples must never ship).
