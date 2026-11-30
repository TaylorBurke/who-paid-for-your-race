# ZIP to district spot checks

20 ZIPs from `data/processed/zip_district.csv`, checked 2026-11-30 against the Census Bureau's published TIGERweb "120th Congressional Districts" polygon layer ([service](https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Legislative/MapServer/0)).

**What this check is, and is not.** TIGERweb is an independent computation from ours (our table aggregates block equivalency files and 2020 block population; the check overlays the official district polygons on the ZCTA polygon), but it comes from the same agency's district data. It is **not** the House "Find Your Representative" tool. That tool needs a manual lookup and was not run for this PR: see the open item below. The check is automated in `scripts/qa/spot_check_zip.py` and touches nothing at house.gov.

**Pass rule.** Every district with our `pop_share` >= 5% intersects the ZCTA polygon, and every district that covers >= 10% of the ZCTA's area appears in our output. Shares are expected to differ between columns: ours are population shares, TIGERweb's are area shares.

Coverage: 12 ZIPs in redrawn states (10 split, 2 whole), 3 split ZIPs in unchanged states (MO, NY, MI), 4 at-large or delegate ZIPs (WY, AK, VT, D.C.), and one non-ZCTA ZIP (10118).

| ZIP | ZCTA | Ours (state-district share) | TIGERweb 120th, area share of ZCTA | Result |
|---|---|---|---|---|
| 78701 | 78701 | TX-10 81%, TX-37 19% | TX-10 76%, TX-37 24% | PASS |
| 77002 | 77002 | TX-18 94%, TX-07 6% | TX-18 91%, TX-07 9% | PASS |
| 90210 | 90210 | CA-36 62%, CA-32 37%, CA-30 1% | CA-32 62%, CA-36 38% | PASS |
| 94110 | 94110 | CA-11 100% | CA-11 100% | PASS |
| 43215 | 43215 | OH-03 63%, OH-15 37% | OH-15 57%, OH-03 43% | PASS |
| 28382 | 28382 | NC-03 68%, NC-07 32% | NC-03 61%, NC-07 39% | PASS |
| 84047 | 84047 | UT-01 59%, UT-04 41% | UT-01 63%, UT-04 37% | PASS |
| 36785 | 36785 | AL-02 75%, AL-07 25% | AL-02 56%, AL-07 44% | PASS |
| 33312 | 33312 | FL-25 56%, FL-20 44% | FL-25 71%, FL-20 29% | PASS |
| 70062 | 70062 | LA-02 70%, LA-01 30% | LA-02 86%, LA-01 13% | PASS |
| 37016 | 37016 | TN-04 65%, TN-06 35% | TN-06 59%, TN-04 41% | PASS |
| 38103 | 38103 | TN-05 100% | TN-05 100% | PASS |
| 63015 | 63015 | MO-02 65%, MO-03 35% | MO-02 65%, MO-03 35% | PASS |
| 10118 | 10001 | NY-12 100% | NY-12 100% | PASS |
| 11358 | 11358 | NY-06 58%, NY-03 42% | NY-06 58%, NY-03 42% | PASS |
| 48044 | 48044 | MI-09 66%, MI-10 34% | MI-09 66%, MI-10 34% | PASS |
| 82001 | 82001 | WY-00 100% | WY-00 100% | PASS |
| 99501 | 99501 | AK-00 100% | AK-00 100% | PASS |
| 05601 | 05641 | VT-00 100% | VT-00 100% | PASS |
| 20500 | 20230 | DC-98 100% | DC-98 100% | PASS |

**20/20 pass.**

Observations:

- 10118 (the Empire State Building's own ZIP) has no ZCTA; it falls inside ZCTA 10001 and is assigned there (`zip_match = point_in_zcta`). 05601 and 20500 are likewise ZIPs without a ZCTA of the same code.
- Share gaps (for example 36785: ours 75/25, area 56/44) are expected because people are not spread evenly across a ZCTA. Where the population-vs-area gap matters (split ZIPs), the population share is the better number to show.
- Missouri (63015) is checked against the 120th layer and agrees with our `census_rel` rows because Missouri's 2026 map is the 2022 map.

## Open item: House "Find Your Representative"

The ticket's acceptance names the House lookup. A person should run these by hand at <https://www.house.gov/representatives/find-your-representative>, at least for the split ZIPs in redrawn states (78701, 77002, 90210, 43215, 28382, 84047, 36785, 33312, 70062, 37016). Note the House tool may still reflect the 119th Congress until January 2027, so a mismatch there for a redrawn-state ZIP is expected rather than a bug.
