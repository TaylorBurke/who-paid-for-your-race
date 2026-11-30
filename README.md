# Who Paid For Your Race?

A single-page, scroll-driven data story about outside money in the 2026 U.S. midterms. Type in a ZIP code and see:

1. **Who paid for the ads in your House and Senate races.** Independent expenditures by super PACs and other outside groups, for and against each candidate.
2. **Who funded those groups.** Top donors, how concentrated the money was, and how much passed through groups that don't disclose donors ("dark money").
3. **Where your state stands on Citizens United.** Whether it has passed a resolution calling for a constitutional amendment, whether it has a corporate-powers law (like Hawaii's Act 11 or Montana's I-194), and whether its voters can put an initiative on the ballot.
4. **One concrete thing you can do**, chosen for your state's situation, linking to the organizations already doing the work.

> **Status:** planning. Work is tracked as GitHub issues under three epics (see below). No data or site yet.

## Why

In the 2026 midterms, candidates and outside groups together spent close to a record [$12 billion](https://www.aljazeera.com/news/2026/11/3/how-us-midterms-have-cost-a-record-12bn-as-cost-of-living-soars). Public Citizen [found](https://www.citizen.org/article/millionaires-and-billionaires-fuel-2026-super-pac-spending/) that **515 donors gave $4.2 billion, about 73% of all super PAC money**. National totals are abstract. Showing people the money in *their own* race is not.

Meanwhile, the fight has moved to the states. [Hawaii](https://mauinow.com/2026/05/15/governor-signs-bill-into-law-limiting-corporate-political-spending-in-hawai%ca%bbi/) and [Montana](https://dailymontanan.com/2026/11/03/montana-favoring-initiative-seeking-to-limit-dark-money/) have both limited corporate election spending by redefining what corporations chartered in the state may do, and other states are preparing their own versions. This page connects "here's the money" to "here's what your state can do about it".

## Principles

- **Nonpartisan data, clear methods.** Money for and against both parties is shown the same way. Every number links to its source, and every estimate is labeled as one.
- **Primary sources first.** FEC filings are the backbone. Secondary analyses (OpenSecrets, Public Citizen and others) are used to cross-check, with attribution, and within their terms of use.
- **Real people, real words.** The page points people to call, meet, testify and volunteer in their own words. It never generates letters or comments to send to officials in bulk.
- **Fast and accessible.** Static site, small data payloads, WCAG AA, honors `prefers-reduced-motion`, works on a phone.

## Roadmap

| Epic | What it covers |
|---|---|
| **1. Gather data** | FEC independent expenditures and super PAC receipts, 2026 races and results, ZIP-to-district crosswalk, state policy status, congressional positions, sourced headline facts. Reproducible fetch scripts with a provenance manifest. |
| **2. Clean data** | Schema, joins, deduping amended filings, donor entity resolution, tracing dark-money pass-throughs, the method for attributing donors to races, concentration metrics, validation against published totals, compact web-ready JSON. |
| **3. Build the page** | Design direction, narrative storyboard, ZIP lookup, animated national hero, race cards, state status map, action module, scroll animations, responsive layout, accessibility, performance, social cards, deploy to GitHub Pages. |

See the [issues](../../issues) for the detailed tickets. Each epic issue lists its sub-issues.

## Working on this repo (humans and agents)

Read [`CLAUDE.md`](CLAUDE.md) before starting. Briefly:

- **Search for relevant skills before starting a ticket.** Each epic names the skill areas that apply (data journalism, geospatial, dataviz, design, motion, web performance and so on). Load the matching skill before writing code.
- Pick up one ticket at a time, work on a branch, and open a PR that closes the ticket.
- Raw downloads go in `data/raw/` (gitignored). Only scripts, small derived outputs and the provenance manifest are committed.

### Setup and commands

Needs [`uv`](https://docs.astral.sh/uv/) and Python 3.12+. Dependencies are in `pyproject.toml` and locked in `uv.lock`; `uv sync` creates a project-local `.venv`.

```
cp .env.example .env    # then fill in API keys (never commit .env)
make test               # unit tests
make gather             # fetch raw data (stub until Epic 1 tickets land)
make all                # gather, clean-data, validate, site
```

| Env var | Purpose |
|---|---|
| `FEC_API_KEY`, `CONGRESS_API_KEY` | api.data.gov keys |
| `LEGISCAN_API_KEY` | LegiScan API key |
| `WPFYR_RAW_DIR` | Where raw downloads live. Defaults to `<repo>/data/raw`. Set it to keep multi-GB files on another drive. |

Fetch scripts use `wpfyr.provenance.download(url, dest, license=..., notes=None, force=False)`, which caches, streams to disk and records URL, retrieval time, size, SHA-256 and license in `data/manifest.json` (paths relative to the raw dir). Source terms are summarized in [`docs/data-sources.md`](docs/data-sources.md).

## Data sources (planned)

- [FEC bulk data and API](https://www.fec.gov/data/browse-data/?tab=bulk-data): independent expenditures (Schedule E), committee receipts (Schedule A), candidate and committee master files.
- [Census](https://www.census.gov/geographies/reference-files/time-series/geo/relationship-files.html): ZCTA-to-congressional-district relationship files, plus state-level maps for districts redrawn mid-decade.
- [Congress.gov API](https://api.congress.gov/): sponsors and cosponsors of amendment resolutions and the DISCLOSE Act.
- State policy status: [American Promise](https://americanpromise.net/), [Free Speech For People](https://freespeechforpeople.org/state-resolutions-support-amending-constitution/), [Ballotpedia](https://ballotpedia.org/), [NCSL](https://www.ncsl.org/) and state legislature sites.
- Cross-checks: [OpenSecrets](https://www.opensecrets.org/), [Public Citizen](https://www.citizen.org/).

## License

| What | License |
|---|---|
| Code (scripts, site source) | [MIT](LICENSE) |
| Our own content: processed datasets, methodology, page text, charts | [CC BY 4.0](LICENSE-CONTENT): reuse freely, credit "Who Paid For Your Race" with a link to this repo |
| Third-party data and content | Keeps its owner's license or terms. FEC and Census data are U.S. government works in the public domain. Secondary sources (OpenSecrets, Public Citizen, advocacy groups, news outlets) are credited wherever we use them; their terms are recorded in `data/manifest.json` |
| Datasets derived from share-alike sources (e.g. `data/manual/results_2026.csv` and `roster_120th.csv`, built from Wikipedia) | CC BY-SA 4.0, inherited from the source, with attribution as noted next to the file |

Our CC BY license covers only what we created. It does not relicense anyone else's data.
