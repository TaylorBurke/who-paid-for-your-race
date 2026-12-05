# Design: "Optical-scan ballot"

Picked by the owner on 2026-12-04 (issue #23) from three directions shown side by side and judged blind: [`design/directions.html`](../design/directions.html). The column now known as A is this direction. B (an itemized receipt) and C (the "Paid for by" disclaimer) were not picked.

Tokens live in [`site/styles/tokens.css`](../site/styles/tokens.css). Every colour, font, size, rule and duration on the site references a token; add a token on purpose instead of writing a one-off value.

## The idea

The 2026 general-election ballot becomes the page. Each race card is a contest block, and the outside money is printed beside each candidate's oval. People recognise a ballot on sight, and a ballot is about the same choice the page is about. That rules out both news data-story habits: the white page with red/blue charts, and the dark "follow the money" look.

## Colour

| Token | Value | Use |
|---|---|---|
| `--color-ground` | #F6F1E3 | Ballot cream, the page |
| `--color-paper` | #FFFDF6 | Inside contest blocks |
| `--color-ink` | #1B1B1B | Text, rules, header bars, the main button |
| `--color-ink-2` | #4A463D | Ledes, hints, sources |
| `--color-tint` | #E8D9A8 | The one process tint: the top band and text selection, nothing else |
| `--color-for` | #008AA3 | Money spent **for** a candidate |
| `--color-against` | #CC5A00 | Money spent **against** a candidate |

Rules:

- **Colour means for or against, never party.** No red or blue anywhere. Party is a text label in parentheses, as on a real ballot: "Jane Doe (Democratic)".
- The for/against pair passed the dataviz palette validator (lightness band, chroma floor, colour-blind separation, contrast on the cream ground). Re-run `scripts/validate_palette.js` from the dataviz skill if either value changes.
- Colour never works alone: every bar carries a "For" or "Against" label and a dollar figure, and each chart has a table view.
- The action colour is ink, not a hue. Focus rings use `--color-for` at 3px.

## Type

- **Public Sans** for reading. It is the U.S. government's open typeface and close to the type on real ballots.
- **Archivo** at expanded width (`--head-stretch`, 118 to 122%) for headlines, contest header bars (capitals on black) and the big figures.
- Both are SIL Open Font License. **Self-host them from `site/fonts/`.** The page tells readers "your ZIP stays in your browser; we only load our own files", so no Google Fonts or other third-party requests in production. The comparison page loads Google Fonts only because it is a mock-up.
- Figures in tables and bars use tabular numerals; the one large figure per section uses proportional numerals.
- Line length stays at or under `--measure` (44ch) for ledes.

## System

- **Square corners everywhere.** `--radius` is 0. Ovals are the only round shape.
- **Contest blocks:** a 2px ink rule around the block, a black header bar with wide capitals, 1px hairlines between candidates.
- **Ovals:** 20×13px, 1.6px ink stroke. The winner's oval is filled. Unit charts are rows of ovals: filled ovals are the counted share.
- **Money bars** grow from the right of the oval. **Every contest on the page shares one dollar scale**, so a quiet race looks quiet beside an expensive one. Bars are 10px high, square at the baseline and slightly rounded at the data end.
- **Registration marks** in the top corners and a **timing-mark column** down the left edge of each section (`--gutter-marks` keeps that edge clear). They are decoration only: `aria-hidden`.
- **One large figure per section.** Everything else stays at text size.
- **Every spender row is the same instrument at the same scale**: never a bespoke chart per spender.
- Touch targets are at least 48px (`--target-min`).

## Motion

The one signature moment: when a contest scrolls into view, the winner's oval is inked in with a pen stroke (SVG `stroke-dashoffset`, `--dur-ink`), then filled (`--dur-fill`), then the money bars extend from the ovals (`--dur-bar`, staggered by `--stagger`). One moment per contest; nothing loops.

With `prefers-reduced-motion: reduce`, every duration is 0 and the reader sees the end state: ovals filled, bars at full length.

## Story order (from the direction plan)

1. Ballot header and the ZIP write-in field.
2. The record total: one large figure on a quiet page.
3. The 515 donors: a unit chart of ovals, the $1M+ donors' share filled in.
4. Your contests: House and Senate blocks with outside money beside each oval.
5. Who funded the spenders: an "instructions to voter" style panel with the money flow.
6. Your state: a tile map of ovals, states marked by status on the amendment.
7. Close: "Your move" as the ballot's final contest, with the ZIP field again.

## What the comparison page left open

- The top band read "Official general election ballot". It now reads "General election · November 3, 2026" so the page never claims to be an official ballot. Keep it that way.
- Dark mode was not designed. Ballots are paper and the page is read on phones in daylight; if a dark mode is added later, it gets its own validated steps, not an automatic flip.
- The example candidates, groups, ZIP 99901 and dollar amounts on the comparison page are example data. The $11.9 billion projection (OpenSecrets via Tampa Free Press) and the 515 donors / 73% figure (Public Citizen) are real and sourced there.
