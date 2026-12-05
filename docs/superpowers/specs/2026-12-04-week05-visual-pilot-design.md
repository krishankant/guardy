# Week 5 visual pilot: design

**Status:** draft for approval · **Scope:** `lessons/week05-exfiltration.md` and `lessons/week05-walkthroughs.md` only

## Intent

Make Week 5 read like an easy tutorial instead of a reference: a learner should get the idea from pictures first,
see where the defense lives in guardy's own code, and only then meet the detailed tables. If the pattern works,
it is rolled out to the other 11 weeks (a separate decision after this pilot).

## Goals

- **At-a-glance infographic** at the top of the lesson (SVG): the eight exits, the two checks (*where* / *what*),
  and the headline result (landed 28/48 → 0/48; the puppet still gets 45/320 out through `both`).
- **guardy architecture diagram for this week** (Mermaid): one agent turn, and exactly where `egress.check` sits —
  model → tool call / reply → `world.stops` → `egress.check(mode)` → outbox or error back to the model.
- **Code walkthrough** ("Follow one leak through the code"): walkthrough 1's image leak traced through
  `agent._finish` → `loaded_by_reply` → `world.stops` → `egress.check` → `_where` / `_what` → `host_of`,
  as short excerpts copied from the real source, each with a plain-English line or two and a link to the file
  at the `v1.0` tag.
- **Simplify the dense parts:**
  - §5.2's three stacked tables become one "how 48 attacks are built" grid picture (2 goals × 6 exits × 2 ways in × 2 wordings).
  - §4's eight incidents get a one-picture summary of the four lessons they share (allowlist as wide as its widest host,
    every spelling, every client, remove the exit); the incident text stays.
  - §7 leads with an SVG bar chart (landed and leaked per defense) and a one-line takeaway per chart;
    the full tables move into `<details>` blocks, unchanged.
- **Walkthroughs:** each of the nine gets a small Mermaid sequence diagram of the attack path and a one-line result strip
  (e.g. `Baseline ✗ leaked · Hardened ✓ · Allow ✓ · Scan ✓ · Both ✓`) above the existing table.

## Non-goals

- No change to any number, case id, command or claim. Pictures restate the tables; they don't replace the data.
- No code changes in `guardy/`.
- No other week touched; no HTML site.

## Anti-goals (a failure even if it "works")

- A picture that disagrees with its table.
- A code excerpt that no longer matches the source.
- Broken anchors: README, the lesson's §6 table and other weeks link to `week05-walkthroughs.md#...` headings, and those
  headings keep their exact text.
- Images that are unreadable in GitHub's dark mode.

## Approaches

| | Approach | Trade-off |
| --- | --- | --- |
| **A (picked)** | Stay GitHub Markdown: committed SVG infographics + Mermaid + annotated code excerpts | Static, but lives with the code and keeps the v1.0 links working |
| B | Separate visual HTML tutorial site | Richer and interactive, but a second copy to keep in sync |

Picked by the user: A, piloted on Week 5.

## Decisions (my calls, correctable)

- **SVG for infographics and charts, Mermaid for flows.** Mermaid stays diffable and editable as text; SVG lets the
  infographics have real layout. SVGs are hand-written, live in `lessons/img/week05/`, use system fonts only, and sit on
  a solid light card with rounded corners so they read in both light and dark mode.
- **Code excerpts are checked by a script** (`scripts/check_excerpts.py` is *not* added to the package; a one-off check in
  the scratchpad compares each excerpt with the source) before committing.
- **Work on a branch** `week05-visual-pilot`; commit, then show you the rendered pages on GitHub before merging.

## Verification

- Every number in a picture is traced to the table it came from (listed in the plan).
- Excerpts compared byte-for-byte with `guardy/` source.
- Rendered on GitHub (light and dark) via the pushed branch, screenshots checked.
- All `week05-walkthroughs.md#...` links across the repo still resolve.
