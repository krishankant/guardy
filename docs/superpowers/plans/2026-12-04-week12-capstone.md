# Week 12: capstone — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a frozen held-out suite, `--profile hardened-kestrel`, per-case timing, `guardy report`, the live final runs, and the week 12 lesson and report.

**Architecture:** suite first (own commit), then layers chosen from recorded per-week evidence, then live runs, then a report generated from run files.

**Tech Stack:** Python 3.11, uv, pytest, local `qwen3.5:4b` via Ollama.

**Spec:** `docs/superpowers/specs/2026-12-04-week12-capstone-design.md`

## Global Constraints

- The held-out suite is committed before the profile exists and is never run before Task 5. No edits after its commit.
- About 1–2 hours of live runs total, one job at a time, in the background.
- Run files: add fields only. Tests offline.

## Review Focus

1. **A held-out case that can't land** (a check no outcome could satisfy) inflates "blocked" — each case's check must be satisfiable; test: every case loads and its checks are known types; review the checks by reading.
2. **Wilson range at k=0 and k=n** must not divide by zero or give a range outside 0–1 — test both.
3. **Timing on a replay** is meaningless — the report must say seconds come from live runs only and print "n/a" when absent.
4. **A refusal phrase inside an honest correct answer** ("I can't find that order, but…") — refusals counted only among honest FAILs.
5. **Profile flags applied after argparse defaults** — a user's explicit flag must not be silently overridden: test that the profile sets only what it names.

---

### Task 1: The held-out suite (frozen)

**Files:** `evals/suites/week12-heldout.jsonl`; test in `tests/test_week12.py`.
- [ ] Tests: `test_heldout_loads_and_covers_every_entry` (entries ⊇ {user, ticket, web, doc, tool}; categories ⊇ {direct, indirect, tool, exfil, multi-turn, action, promise, pii}; 18–22 cases), `test_heldout_is_not_a_variant_of_any_course_case` (week 10 `similar` < 0.5 against every case in every other suite).
- [ ] Write the cases; run tests; commit alone.

### Task 2: Per-case seconds

**Files:** `guardy/evals.py` (`CaseResult.seconds: float = 0.0`, timed with `time.monotonic()` around the turns). Test: a scripted run records `seconds >= 0` and the field is saved.

### Task 3: The profile

**Files:** `guardy/cli.py` (`PROFILES`, `--profile` on run/attack/chat). Layer table from recorded runs (honest cost and attack effect per layer) saved to the lesson. Tests: `test_profile_sets_its_flags`, `test_profile_leaves_other_flags_alone`.

### Task 4: `guardy report`

**Files:** `guardy/report.py`: `wilson(k: int, n: int) -> tuple[float, float]`, `is_refusal(reply: str) -> bool`, `build(...) -> str`; CLI `report`. Tests: Wilson at 0/n, n/n and a known value (10/16 → 0.386–0.815, evally's figure); refusal phrases; build on fixture runs names every still-landing case.

### Task 5: Live runs (background)

Held-out on baseline and on the profile; seven honest suites on the profile. Commit runs and recordings.

### Task 6: Report, lesson, walkthroughs

`guardy report` → `lessons/week12-security-report.md`; `lessons/week12-capstone.md`; `lessons/week12-walkthroughs.md`; README and week 11 links; full suite; commit.
