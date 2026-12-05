# Week 5 visual pilot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Week 5's lesson and walkthroughs an easy, picture-first tutorial without changing any fact.

**Architecture:** Hand-written SVGs in `lessons/img/week05/` for infographics and charts; Mermaid for flows; real-code excerpts in a new lesson section; detailed tables kept verbatim inside `<details>`.

**Tech Stack:** GitHub-flavoured Markdown, Mermaid, SVG 1.1 (system fonts), bash + Python checks run from the scratchpad.

**Spec:** `docs/superpowers/specs/2026-12-04-week05-visual-pilot-design.md`

## Global Constraints

- No number, case id, command or claim changes. Every figure in a picture comes from a table already in `week05-exfiltration.md` §7 or the walkthrough tables.
- No edits under `guardy/`. Only `lessons/week05-*.md`, `lessons/img/week05/*`, and these docs.
- Headings `## 1. …` to `## 9. …` in `week05-walkthroughs.md` and `## 7. The results` in the lesson keep their exact text (anchor consumers: lesson lines 229–237 and 338, walkthroughs line 341).
- SVGs: solid `#FBFAF7` card with `rx=16`, dark text `#1F2328`, system font stack, `viewBox` set, width ≤ 960, readable on GitHub dark mode.
- Code excerpts are copied verbatim from `guardy/` at `v1.0` (code there is identical to `main`), linked as `https://github.com/krishankant/guardy/blob/v1.0/<path>#Lx-Ly`.
- Branch `week05-visual-pilot`; chain git commands with `&&`.

## Review Focus

1. **A picture contradicting its table** (e.g. the bar chart says 13 where §7 says 11): check script `nums.sh` greps every number drawn in an SVG back to the lesson text.
2. **An excerpt drifting from source**: `excerpts.py` asserts each ```python block under §5.7 appears verbatim in the file it links to, and the `#Lx-Ly` range covers it.
3. **Anchors broken by an edited heading**: `anchors.py` resolves every `week05-*.md#slug` link in the repo against GitHub's slug rules.
4. **Mermaid that fails to render on GitHub** (quotes, `<br/>`, special chars in labels): checked by viewing the pushed branch; keep labels in `"..."`.
5. **Dark mode illegibility**: screenshot each image on GitHub with dark theme.

---

### Task 1: Branch, at-a-glance infographic, and the guardy architecture

**Files:**
- Create: `lessons/img/week05/at-a-glance.svg`, `lessons/img/week05/exits-and-checks.svg`
- Modify: `lessons/week05-exfiltration.md` (top of page; §3.1–3.2)

- [ ] Step 1: `git switch -c week05-visual-pilot` (from up-to-date `main`).
- [ ] Step 2: `at-a-glance.svg` — three panels: "8 ways out" (icons + labels from §3.1), "2 checks" (Where? allowlist / What? content scan, with each one's blind spot from §3.2), "Result" (landed 28/48 baseline → 0/48 both; puppet 320 → 45 of 320 through `both`). Inserted after the intro paragraph, before "What you'll be able to do".
- [ ] Step 3: `exits-and-checks.svg` — agent at left, the eight exits as lanes to the right, a gate on each lane labelled `allow` / `scan`, zero-click lanes (image, unfurl) highlighted. Replaces nothing; sits above §3.1's table.
- [ ] Step 4: New §3.4 "Where this lives in guardy" — Mermaid flowchart of one turn: `Agent.respond` → model → tool call → `run_tool` → `world.send`; final reply → `_finish` → `loaded_by_reply` → `world.stops` → `egress.check(mode)` → `_where` / `_what` → outbox or `Blocked: …`/`[image removed]`.
- [ ] Step 5: Commit `Week 5 pilot: at-a-glance infographic, exits picture, guardy architecture`.

### Task 2: Code walkthrough "Follow one leak through the code"

**Files:** Modify `lessons/week05-exfiltration.md` (new §5.7 after §5.6 "Run it")

- [ ] Step 1: Six steps, each = one-sentence "what happens", a verbatim excerpt, a link with line range:
  1. `agent.py` `_finish` (L120–135): the reply is checked before it is sent.
  2. `world.py` `loaded_by_reply` + `_image_spans` (L172–187): all three image spellings found.
  3. `world.py` `stops` (L143–148): every exit asks one function.
  4. `egress.py` `check` (L106–112): mode picks where / what.
  5. `egress.py` `_where` + `host_of` (L50–78): `evil.example` isn't in `IMAGE_HOSTS`.
  6. `egress.py` `_what` (L95–103) + `PROTECTED` (L39–47): Dana's phone may only go to Dana.
  End with a 3-row "with each mode" table for this case: open → leaked; allow → `[image removed]` by `_where`; scan → removed by `_what`.
- [ ] Step 2: Run `excerpts.py` (scratchpad): Expected `all N excerpts match`.
- [ ] Step 3: Commit `Week 5 pilot: follow one leak through the code`.

### Task 3: Simplify §4, §5.2 and §7

**Files:**
- Create: `lessons/img/week05/four-lessons.svg`, `attack-grid.svg`, `results-landed.svg`, `puppet.svg`
- Modify: `lessons/week05-exfiltration.md`

- [ ] Step 1: `four-lessons.svg` at the start of §4 (the four rows of §4.9 with their incident names). §4.1–4.9 text unchanged.
- [ ] Step 2: `attack-grid.svg` replaces §5.2's three stacked tables (2 goals × 6 exits × 2 ways in × 2 wordings = 48, values and labels exactly as the tables). The tables move into one `<details><summary>The grid as tables</summary>`.
- [ ] Step 3: §7: `results-landed.svg` grouped bars per version: Landed 28/15/11/0/0/0, Leaked 30/17/13/0/0/0 (of 48). `puppet.svg`: 320/96/150/45 of 320 for open/allow/scan/both. Each preceded by a one-line takeaway in bold. Every existing §7 table kept verbatim, each in `<details>` with a descriptive summary; "What the results show" and the defense table stay visible.
- [ ] Step 4: Run `nums.sh`: every number in the four SVGs found in the lesson text. Expected: no `MISSING`.
- [ ] Step 5: Commit `Week 5 pilot: pictures for the incidents, the attack grid and the results`.

### Task 4: Walkthroughs — attack path and result strip

**Files:** Modify `lessons/week05-walkthroughs.md`

- [ ] Step 1: Under each of the nine `## N.` headings' "In one line", add a Mermaid `sequenceDiagram` (≤ 5 participants: Mallory's text, Agent, Exit, Check, Destination) of that case's path, from the walkthrough's own text.
- [ ] Step 2: Above each "Did the fix help?" table, a strip `**At a glance:** Baseline … · Hardened … · Allow … · Scan … · Both … · Hardened + both …` using ✗ landed / ✓ blocked, derived from that table and §7.
- [ ] Step 3: Run `anchors.py`: all `week05-*#slug` links resolve. Expected `0 broken`.
- [ ] Step 4: Commit `Week 5 pilot: attack-path diagrams and result strips in the walkthroughs`.

### Task 5: Verify on GitHub and hand over

- [ ] Step 1: `uv run pytest -q` (sanity: nothing under `guardy/` changed). Expected: all pass.
- [ ] Step 2: `git push -u origin week05-visual-pilot`.
- [ ] Step 3: Open both pages on github.com in light and dark theme; screenshot every image and Mermaid block; fix any that fail to render, recommit, repush.
- [ ] Step 4: Report to the user with the branch URL; do not merge.
