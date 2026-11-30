# Actions catalog: decision table and field dictionary

Status: draft for owner sign-off. Partner-organization review of links and wording is **deferred by owner**; no organization was contacted. Facts were gathered from public websites on 2026-11-30.

Source file: [`actions.yaml`](actions.yaml). It has `organizations`, `state_actions` (an `actions` library plus a `situations` lookup) and `talking_points`.

## Decision table in plain English

A state's situation is three fields from `data/manual/state_status.csv`: `corporate_powers`, `amendment_resolution` (yes/no) and citizen initiative available (yes/no). That is 6 x 2 x 2 = 24 keys, written `corporate_powers|amendment_resolution|initiative`, for example `none|no|yes`. Rules are applied top to bottom; the first match gives the primary action.

| # | If `corporate_powers` is | Then the primary action is | Secondary actions |
|---|---|---|---|
| 1 | `enacted` | Support your state's corporate-powers law | Call Congress, join a group |
| 2 | `passed_challenged` | Follow your state law's court challenge | Call Congress, join a group |
| 3 | `pending_bill` | Ask legislators to back the pending bill | Join a group, call Congress |
| 4 | `planned_initiative` and initiative = yes | Volunteer for your state's ballot initiative | Call Congress, join a group |
| 5 | `none`, `unknown`, or `planned_initiative` with initiative = no, and `amendment_resolution` = no | Ask legislators to pass an amendment resolution | Ask for a corporate-powers bill; ask about an initiative (if initiative = yes); confirm status (if `unknown`); call Congress |
| 6 | Same as 5, and `amendment_resolution` = yes | Ask legislators for a corporate-powers bill | Ask about an initiative (if initiative = yes); confirm status (if `unknown`); call Congress |

Notes:

- Rules 1 to 3 ignore the amendment and initiative fields, because a state with a law or bill already has a more specific action.
- `planned_initiative` with initiative = no is a data conflict. It is treated like `none` and should be checked in the state-status data.
- Every situation includes `call_congress` as a secondary action, which carries the talking points.
- The state is not told what to think. Actions say "ask" and "follow"; people choose their own words.

## Field dictionary

### `organizations[]`

| Field | Meaning |
|---|---|
| `id` | Stable snake_case key, used by `org_ids`. |
| `name`, `url` | Official name and home page. |
| `description` | One neutral sentence, under 25 words, in our own words. |
| `approach` | One or more of `amendment`, `state_corporate_powers`, `disclosure`, `public_financing`, `litigation`, `research`, `organizing`. |
| `position_on_amendment` | `supports`, `opposes` or `no_position` on a constitutional amendment overturning Citizens United. `no_position` means we found no stated position, not that none exists. |
| `position_source` | URL of the organization's own statement. Null when `no_position`. |
| `position_note` | Optional caveat or quotation. |
| `volunteer_url` | The organization's own volunteer page, if one was found. Null otherwise. |
| `get_involved_url`, `chapters_url` | Optional general or local-group pages. |
| `nonprofit_type` | `501(c)(3)` or `501(c)(4)` only if the organization states it. Null otherwise. |
| `sources` | Pages used for this entry. |
| `logo_use` | Always `do_not_use_without_permission`. |

### `state_actions.actions.<id>`

| Field | Meaning |
|---|---|
| `id`, `title` | Key and an imperative title under 8 words. |
| `why` | One sentence of reason. |
| `how` | 2 to 4 short steps. |
| `org_ids` | Organizations to link, from `organizations`. |
| `official_link_type` | Kind of official link the page should build: `state_legislature_bill_tracker`, `state_election_office`, `house_member_contact`, `senate_member_contact`. `official_link_types` lists several. |

### `state_actions.situations.<key>`

`primary_action` is exactly one action id. `secondary_actions` is an ordered list of other action ids.

### `talking_points[]`

`id`, `text` (a short fact or ask) and `sources`. These are for people to adapt in their own words. There are no letters, templates or send features.

## Open items for the owner

- Sign off on all wording.
- ACLU: its national pages say it opposes limiting-amendments and "supports a comprehensive and meaningful system of public financing". We did not find the phrase "small-donor" there, so the catalog does not use it for the ACLU.
- Positions marked `no_position` (Transparent Election Initiative, Brennan Center, Campaign Legal Center, Issue One, Represent.Us) mean we found no public statement; confirm before publishing.
- Several organizations have no volunteer page found (`volunteer_url: null`); Transparent Election Initiative's own site could not be read.
- Montana I-194 passed Nov 3, 2026 (about two-thirds yes) and faces a federal lawsuit the state AG declined to defend; re-check litigation status before launch. Hawaii Act 11 is under federal challenge.
- Partner outreach (asking organizations to review their links and wording) is deferred by owner.

## Terms note

Organization names and links are used for reference only. Logos are not used without permission. Descriptions are our own words and do not quote or copy organizations' copy, except for brief attributed quotations in `position_note`. Our own content is CC BY 4.0; organizations' content keeps its own terms.
