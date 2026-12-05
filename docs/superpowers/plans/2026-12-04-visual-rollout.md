# Visual rollout to weeks 1–4 and 6–12: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Give every other week the treatment the user approved on the Week 5 pilot.

**Architecture:** Same as the pilot: hand-written SVGs in `lessons/img/weekNN/`, Mermaid for flows, verified code
excerpts in a "follow it through the code" section, results tables kept verbatim inside `<details>`.

**Spec:** `docs/superpowers/specs/2026-12-04-week05-visual-pilot-design.md` (approved; the pilot is its reference
implementation, merged at `1e3f3b8`). The user approved the rollout after reviewing the pilot.

## Global Constraints

Every constraint of the pilot spec, per week: no number, case id, command or claim changes; no edits under `guardy/`;
headings other pages link to keep their exact text; SVGs on a `#FBFAF7` card, system fonts, `viewBox`, width ≤ 960;
excerpts verbatim from `guardy/` at `v1.0`; quoted outputs from a real run.

## Per-week recipe (one task per week, in order 1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12)

- [ ] **At a glance** (`at-a-glance.svg`) after the intro: the week's idea, its defense or method, its headline numbers.
- [ ] **Where this lives in guardy**: a compact `flowchart LR` (≤ 9 nodes) of the week's mechanism in the lab's code.
- [ ] **Follow it through the code**: a `### N.M Follow ... through the code` subsection at the end of the build
      section, 3–6 linked excerpts of the week's own module, one case traced end to end, a "try it" command.
- [ ] **Results**: at least one chart SVG of the week's main results table, a bold one-line takeaway before each
      results block, the tables themselves inside `<details>`.
- [ ] **Walkthroughs**: a short attack-path `sequenceDiagram` under each walkthrough's "In one line", a result strip
      where the walkthrough has a per-version result, and the strip legend near the top.
- [ ] **Verify**: `python3 <kit>/check.py NN` → `OK`; render the SVGs locally and look at them; commit
      `Week NN visuals: ...`; push the branch.

## Finish

- [ ] `uv run pytest -q` passes; all weeks' checks pass; GitHub render check per week at the commit SHA
      (images load, Mermaid renders, no render errors); merge `visual-rollout` into main (fast-forward) and push.

## Review Focus

1. A picture contradicting its table (`check.py` nums).
2. An excerpt drifting from source (`check.py` excerpts, plus a negative control once).
3. Anchors broken across weeks (`check.py` anchors, repo-wide).
4. Mermaid that fails on GitHub (no `;` or `#` in sequence messages; labels quoted in flowcharts).
5. Overlong diagrams (flowcharts left-to-right; GitHub iframe height ≤ ~600 px).
