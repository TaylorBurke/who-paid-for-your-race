# Data sources

Every third-party source is recorded here and, per file, in `data/manifest.json` (URL, retrieval time, bytes, SHA-256, license). Later tickets fill in the rows. "TBD" means not yet reviewed.

Raw files live in `$WPFYR_RAW_DIR` (default `data/raw/`, gitignored) and are fetched with `scripts/wpfyr/provenance.py:download()`.

| Source | What we use it for | License / terms | Ticket |
|---|---|---|---|
| [FEC bulk data](https://www.fec.gov/data/browse-data/?tab=bulk-data) | Independent expenditures (Schedule E), receipts (Schedule A), candidate and committee master files | U.S. government work, public domain. FEC bars using contributor names/addresses for solicitation or commercial purposes (52 U.S.C. 30111(a)(4)) | TBD |
| [FEC API](https://api.open.fec.gov/developers/) | Same data via API; needs `FEC_API_KEY` | Same as FEC bulk data; api.data.gov terms apply | TBD |
| [Census relationship files](https://www.census.gov/geographies/reference-files/time-series/geo/relationship-files.html) | ZCTA-to-congressional-district crosswalk, redrawn-district maps | U.S. government work, public domain | TBD |
| [Congress.gov API](https://api.congress.gov/) | Sponsors and cosponsors of amendment resolutions and the DISCLOSE Act; needs `CONGRESS_API_KEY` | Public domain; api.data.gov terms apply | TBD |
| [American Promise](https://americanpromise.net/) | State resolution status | TBD, review terms before use | TBD |
| [Free Speech For People](https://freespeechforpeople.org/state-resolutions-support-amending-constitution/) | State resolution status | TBD, review terms before use | TBD |
| [Ballotpedia](https://ballotpedia.org/) | State initiative rules, ballot measures | TBD (CC BY-SA on much content; verify per page) | TBD |
| [NCSL](https://www.ncsl.org/) | State policy status | TBD, review terms before use | TBD |
| State legislature sites / [LegiScan](https://legiscan.com/) | Corporate-powers laws and bills; needs `LEGISCAN_API_KEY` | TBD, review LegiScan API terms | TBD |
| [OpenSecrets](https://www.opensecrets.org/) | Cross-check only, with attribution | Restrictive terms; do not bulk download or republish | TBD |
| [Public Citizen](https://www.citizen.org/) | Cross-check only, with attribution | TBD, credit and link | TBD |
