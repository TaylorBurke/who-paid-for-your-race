# Congressional district maps used in the November 2026 election

Researched 2026-11-30. **Nine states used a map different from the 2024 (119th Congress) one**; every other state, D.C. and Puerto Rico kept its 2024 boundaries. The authoritative list for our data is the U.S. Census Bureau's own: it built 120th Congress block equivalency files for exactly these nine states ([Census 120th Congress page](https://www.census.gov/programs-surveys/decennial-census/about/rdo/congressional-districts.120th_Congress.html), [block equivalency file page](https://www.census.gov/geographies/mapping-files/2027/dec/rdo/120-congressional-district-bef.html)). We cross-checked each against [NCSL's mid-decade tracker](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting) and the news coverage linked below.

## States with a new map (120th Congress)

| State | How the new map came about | Enacted / adopted | Sources |
|---|---|---|---|
| Texas | Legislature (mid-decade). A federal court ordered the 2021 map back in Nov 2025; the U.S. Supreme Court stayed that order (Nov 21 and Dec 4, 2025), so the 2025 map stayed in effect. | Aug 29, 2025 | [NCSL](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting), [Texas Legislative Council PlanC2333 packet](https://data.capitol.texas.gov/dataset/748c952b-e926-4f44-8d01-a738884b3ec8/resource/a848102d-929a-428f-bc72-833185f2c78e/download/planc2333_map_packet_8.5x14.pdf) |
| California | Voters approved Proposition 50, which let the legislature's August 2025 maps take effect (through 2030). | Prop 50 approved Nov 4, 2025 | [NCSL](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting) |
| North Carolina | Legislature | Oct 22, 2025 | [NCSL](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting) |
| Ohio | Redistricting commission (second stage after the legislature), bipartisan vote | Oct 31, 2025 | [NCSL](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting), [Ohio Secretary of State release](https://www.ohiosos.gov/office/media-center/categories/press-releases/2025-10-31) |
| Utah | Court-adopted map after courts held the legislature could not override the Prop 4 redistricting rules; appeal rejected Feb 2026 | Nov 10, 2025 | [NCSL](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting) |
| Florida | Legislature (special session) | May 4, 2026 | [NCSL](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting) |
| Tennessee | Legislature, after repealing its ban on mid-decade redistricting; splits Memphis three ways | May 7, 2026 | [NCSL](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting), [AP via WTOP](https://wtop.com/national/2026/05/tennessee-redistricting-plan-splits-memphis-neighbors-and-reshapes-midterms-as-other-states-follow/) |
| Louisiana | Legislature, after *Louisiana v. Callais* (U.S. Supreme Court, April 2026) struck the prior map. Congressional primaries moved to Nov 3, general election Dec 12, 2026. | May 29, 2026 | [NCSL](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting), [PBS NewsHour](https://pbs.org/newshour/politics/louisiana-passes-new-congressional-map-to-eliminate-majority-black-district-give-gop-another-seat) |
| Alabama | The legislature's 2023 map is back in effect after the U.S. Supreme Court lifted the injunction (May 11, 2026) and reversed a later ruling (June 2, 2026). It differs from the court-drawn 2024 map. Special primaries Aug 11. | Court action May-June 2026 | [NCSL](https://www.ncsl.org/redistricting-and-census/changing-the-maps-tracking-mid-decade-redistricting) |

## Attempts that did not change the 2026 map

| State | What happened | Source |
|---|---|---|
| Missouri | Legislature passed a new map in Sept 2025, but a referendum petition was held valid by the Missouri Supreme Court (Sept 3, 2026), which reinstated the 2022 map. On Sept 23, 2026 the U.S. Supreme Court (third time) declined to let the 2025 map be used. **The 2022 map (same as 2024) governs the November 2026 election.** | [SCOTUSblog](https://www.scotusblog.com/2026/09/for-the-third-time-supreme-court-declines-to-allow-missouri-to-use-congressional-map-expected-to/), [CBS News](https://www.cbsnews.com/news/supreme-court-missouri-new-map-2026-midterm-elections/), Census page above |
| Virginia | Constitutional amendment to permit redrawing struck down by the state Supreme Court May 8, 2026; 2021 map stays. | NCSL |
| Indiana | Senate rejected the new map Dec 11, 2025. | NCSL |
| South Carolina, Georgia, Washington | No new map. | NCSL |
| Maryland, New York | Constitutional amendments only; no new 2026 map reported. | NCSL |

Notes and discrepancies:

- **Missouri is the tricky one.** Primary nominees (August 2026) were chosen under the 2025 map, but the general election uses the 2022 map. Trackers disagree on this timeline; NCSL's own page contradicts itself. We follow the Census Bureau, which regenerated its national file on Oct 7, 2026 to drop Missouri's new plan. Missouri uses `census_rel` (2024 boundaries). Missouri voters also repealed the 2025 map through Proposition A in November 2026 per NCSL, which does not affect the 2026 election.
- Louisiana's general election is Dec 12, 2026, after the national Nov 3 date.
- The 120th Congress is seated in January 2027. Census "120th Congress" files are therefore the maps in force for the 2026 election.
- If more courts change a map after this date, rerun `scripts/gather/30_zip_district.py` after Census regenerates its block equivalency files (it re-downloads when the URL's content changes only with `force`; delete the cached file to refresh).
