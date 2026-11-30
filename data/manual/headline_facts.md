# Headline facts

`headline_facts.yaml` holds the sourced national figures for the page (ticket #9). Retrieved 2026-11-30.

## Field dictionary

| Field | Meaning |
|---|---|
| `id` | Stable snake_case key. |
| `label` | Plain-English description, including the measure and any "projection" or "so far" status. |
| `value` | Number in the stated `unit`. Dollar values are whole dollars (FEC cents kept). Approximations ("nearly", "more than") are noted in `notes`. |
| `unit` | `USD`, `percent` or `donors`. |
| `as_of` | Date the figure covers (cutoff of the data, or date of the report when the source gives no cutoff). Approximations are noted. |
| `retrieved` | Date we read the source. |
| `source_name`, `source_url` | Where it was read. If a news outlet or reprint carries a figure from OpenSecrets, the outlet is the source and `notes` says so. |
| `source_type` | `primary_government`, `nonpartisan_research`, `advocacy_group` or `news`. |
| `quote` | Short exact text from the page, or `null` when we did not capture the verbatim sentence (explained in `notes`). |
| `notes` | Caveats, conflicts with other sources, definitions. |

## Open issues in the data

- OpenSecrets.org returned HTTP 403 to our fetcher. OpenSecrets figures come from a Truthout reprint of OpenSecrets' article and from news outlets quoting it. No final post-election OpenSecrets total was found as of 2026-11-30; the $11.9 billion and $3.9 billion figures are projections.
- Source conflicts are recorded side by side, not resolved: total cost ($11.9B vs rounded "$12bn"), outside spending (about $2B at Oct 5 vs $2.49B at Oct 17), super PAC share (more than $1.5B of about $2B vs 98.8%), SLF totals (OpenSecrets, Substack, FEC differ by cutoff date).
- The "100+ super PACs majority-funded by one donor" claim was not found in the Public Citizen page we loaded. It is not recorded as a fact.
- The "73% from individuals, corporations and nonprofits" wording was not found; the page text says 73% of super PAC contributions came from $1M+ donors.
- FEC committee totals show $0 independent expenditures for Senate Majority PAC. Not explained yet.

## Facts we will recompute from FEC data in Epic 2 (ticket #18)

Replace these with our own figures, using the same definitions and cutoff date as the rest of the page:

- Total outside (independent expenditure) spending for 2026, and the super PAC share.
- Spending by top outside groups (Senate Leadership Fund, Senate Majority PAC, Congressional Leadership Fund, House Majority PAC and others).
- Super PAC receipts from $1M+ donors, the number of such donors, and individual donor totals (for example Musk), cross-checked against Public Citizen.
- The 2010 and 2022 outside spending comparison points, on the same definition as 2026.

Stay as cited (cannot be recomputed from FEC): total cost including candidate spending (OpenSecrets), dark money totals (OpenSecrets), Public Citizen's corporate-contribution figure, and the final cycle projections.

## Terms and license by source

We quote only short excerpts, credit the source by name and link wherever a figure is used, and record these in `data/manifest.json` when that file exists. Terms below are our reading and were not independently verified with each publisher; confirm before relying on them for anything beyond short quotation.

| Source | Type | Note |
|---|---|---|
| FEC (openFEC API, bulk files) | `primary_government` | U.S. government data, public domain. FEC rules bar using contributor names and addresses for solicitation or commercial purposes (52 U.S.C. 30111(a)(4)); aggregates are not affected. Credit the FEC. |
| OpenSecrets (Center for Responsive Politics) | `nonpartisan_research` | Credit required. Its site terms limit bulk use and commercial reuse; we use only figures and short excerpts, with attribution. The reprint on Truthout was published with permission, so we cite it, not OpenSecrets' pages. |
| Public Citizen | `advocacy_group` | Advocacy organization; label it as such wherever used. Credit required; short excerpts only. |
| Al Jazeera, Tampa Free Press, Roll Call, Semafor | `news` | Copyrighted; short quotes with credit and link. No reproduction of articles. |
| How the World Really Works (Substack) | `news` | Independent newsletter analysis of FEC data. Short quote with credit; not an authoritative source, so prefer our own FEC figures. |

Our own compiled file is CC BY 4.0 (see the repo `LICENSE-CONTENT`). That license does not extend to quoted third-party text or figures.
