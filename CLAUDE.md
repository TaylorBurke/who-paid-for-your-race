# Instructions for agents working in this repo

This repo builds a single-page, scroll-driven data story: type a ZIP code and see who paid for the outside spending in your 2026 congressional races, where your state stands on Citizens United, and one thing you can do. See README.md for the why.

## Before every ticket: find and load skills

**Search for relevant skills before you write code or prose for a ticket.** List the skills available in your session. If your environment has a skill-finding skill (for example `find-skills`), use it to look for ones you don't have yet. Load the best match before starting. If no skill fits, say so in the PR description.

Skill areas to look for, by epic:

| Epic | Look for skills about | Examples that exist on the owner's machine |
|---|---|---|
| 1. Gather data | data journalism, public records and FEC data, geospatial data, web research | `data-journalism`, `geopandas`, `deep-research` |
| 2. Clean data | data cleaning and verification, entity resolution, statistics, geospatial joins, methodology writing | `data-journalism`, `geopandas`, `xlsx` (for spot-check sheets) |
| 3. Build the page | design direction, dataviz, data storytelling, motion and scroll animation, modern HTML/CSS, accessibility, performance, SEO | `design-skill-catalog` (load first, then the best match), `dataviz`, `data-storytelling`, `gradientdeck`, `tastemaker`, `frontend-design-direction`, `genjutsu:cast` (motion), `modern-web-guidance`, `seo` |

Each epic issue repeats its row. When you find a skill that should be in this table, add it.

## Ground rules

- **Nonpartisan presentation.** Treat money for and against both parties the same way: the same colors, chart types and wording. Use no adjectives about donors or groups that the data doesn't support.
- **Every number has a source.** Record URL, retrieval date and file checksum in `data/manifest.json`. Label every estimate as an estimate and link to the methodology.
- **No bulk messaging.** Never build features that generate letters, comments or posts for people to send to officials in bulk. Action modules link to real organizations and give talking points for people to use in their own words.
- **Respect source terms and licenses.** Prefer FEC and Census primary data. Don't scrape sites whose terms forbid it. Code is MIT, and our own data and content are CC BY 4.0. Third-party data keeps its own license: record it in `data/manifest.json` and credit the source wherever it is used (charts, methodology, footer).
- **Raw data stays out of git.** Bulk downloads go in `data/raw/` (gitignored), and fetch scripts must be able to recreate them. Commit only scripts, small derived files in `data/processed/`, and the web payload in `site/data/`.
- **API keys** (FEC, Congress.gov, LegiScan) come from environment variables. Never commit them, print them or read `.env` files into logs.
- **Visual choices are the owner's.** For palette, type or layout options, build a local side-by-side comparison page and ask; don't pick a final design yourself.

## Workflow

- One ticket per branch. Branch names are `epicN/<issue-number>-short-slug`. The PR body says `Closes #<n>`.
- Keep scripts reproducible: `make gather`, `make clean-data`, `make site` once those exist (see the Epic 1 setup ticket).
- Run validation (Epic 2) before any change to `site/data/` is merged.
