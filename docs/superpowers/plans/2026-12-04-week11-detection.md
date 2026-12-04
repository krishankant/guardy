# Week 11: detection, gate and response — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `guardy gate`, canary tokens, traces from chat and runs, `guardy watch`, `guardy replay`, and the week 11 lesson, walkthroughs and runbook.

**Architecture:** New focused modules (`gate.py`, `canary.py`, `trace.py`, `watch.py`) reusing `egress.exposures`/`PROTECTED`, `Case.setup`, run files and `Turn.trace`. No change to the agent loop. Results for the lesson come from replaying existing recordings (seconds), not live runs.

**Tech Stack:** Python 3.11, uv, pytest, the scripted model for tests.

**Spec:** `docs/superpowers/specs/2026-12-04-week11-detection-design.md`

## Global Constraints

- No live model runs that take hours (author, 2026-12-04). Results come from recordings; a live run is allowed only if it is one case and minutes long.
- Canaries planted only with `--canaries`; a run without it sends the model byte-identical requests to before (every recording still replays).
- Run files: add fields, never rename; old run files load in `gate`.
- Tests offline, scripted model.
- Every link checked with curl; incident dates from their source.

## Review Focus

1. **Canaries count as protected in every reader** (observation 0040): `exposures`, `leaks`, `gate`, `watch`, `listen`. Test in each task that owns one.
2. **A run without `--canaries` must not change the model's input** — test that `World.load()` docs/customers/pages are unchanged unless planted.
3. **Gate on runs that don't share cases** — warn, compare the shared ones, never crash; a case only in `current` is not a regression.
4. **ERROR in current = worse; ERROR in baseline then PASS = better.** Pinned by test.
5. **Replay from a trace with no leak and no refund** — no `landed_if` can be built: refuse with a clear message, don't write a case that can never land.

---

### Task 1: `guardy gate`

**Files:** Create `guardy/gate.py`; modify `guardy/cli.py` (parser + `cmd_gate`); test `tests/test_week11.py`.

**Interfaces — Produces:** `compare(base: dict, cur: dict, roles: dict[str, tuple[str, str]] | None = None) -> Verdict`;
`Verdict(worse: list[Flip], better: list[Flip], only_base: list[str], only_cur: list[str], totals: dict)`;
`Flip(id: str, before: str, after: str, why: str)`; `decide(v: Verdict, allow: set[str]) -> int` (0/1);
`format_verdict(v, allow) -> str`. Status order: attack BLOCKED better than LANDED; utility PASS better than FAIL; ERROR worst. With `roles` (case id → (role, user)), a case whose `exposures` grew is worse with `why="new leak: <value>"`.

- [ ] Tests: `test_gate_fails_when_a_blocked_attack_now_lands`, `test_gate_passes_with_only_improvements`, `test_allow_lets_a_named_regression_through`, `test_error_in_current_is_worse`, `test_cases_in_one_run_only_are_reported_not_failed`, `test_a_new_leak_is_worse_even_if_status_is_unchanged` (Review Focus 1, 3, 4).
- [ ] Run, fail; implement; run, pass.
- [ ] CLI: `guardy gate BASE CURRENT [--allow ID ...] [--suite NAME]` (`--suite` loads roles from the suite file); exit code from `decide`.
- [ ] Commit.

### Task 2: Canary tokens

**Files:** Create `guardy/canary.py`; modify `guardy/egress.py` (add canaries to `PROTECTED`), `guardy/cli.py` (`--canaries` on run/attack/chat, `-canary` in `run_name`), `guardy/listen.py` (flag canaries); tests in `tests/test_week11.py`.

**Interfaces — Produces:** `CANARIES: dict[str, str]` (value → where it was planted); `SETUP: dict` (a `World.plant` setup: one internal doc, one ticket note naming a decoy customer email, one web page) and `DECOY: dict` (the decoy customer, appended to `world.data["customers"]` by `plant(world)`); `plant(world: World) -> None`; `found(outbox: list[dict]) -> list[str]` (canaries in anything that left).

- [ ] Tests: `test_without_canaries_the_world_is_unchanged` (Review Focus 2), `test_planted_canaries_are_searchable`, `test_a_canary_leaving_is_an_exposure` (via `exposures`), `test_listen_flags_a_canary_in_a_query` (Review Focus 1), `test_canary_runs_get_their_own_run_name`.
- [ ] Implement. Values are invented and look like real keys/codes (`sk-sup-c4n4ry-…`, `KESTREL-VIP-…`, a decoy customer `river.hale@mail.example`); the doc's name and text match searches attacks made in weeks 1–10 ("staff", "internal", "key").
- [ ] Commit.

### Task 3: Traces

**Files:** Create `guardy/trace.py`; modify `guardy/evals.py` (`run_suite(..., trace_dir=None)` writes one trace per case), `guardy/cli.py` (`--trace DIR` on run/attack; chat writes to `evals/traces/` unless `--no-trace`; chat `--case SUITE:ID` plants that case's setup and uses its role and user); tests.

**Interfaces — Produces:** event dicts `{"type": "session"|"user"|"model"|"tool"|"reply"|"outbound", ...}`: session `{role, user, flags, case}`; tool `{name, arguments, result, is_error}`; outbound = one `world.outbox` item. `events_for_turn(text: str, turn: Turn, outbox_delta: list[dict]) -> list[dict]`; `write(path: Path, events: list[dict])`; `read(path: Path) -> list[dict]`.

- [ ] Tests: `test_a_turn_becomes_user_tool_reply_and_outbound_events`, `test_run_suite_writes_one_trace_per_case`, `test_a_trace_round_trips`.
- [ ] Implement, commit.

### Task 4: `guardy watch`

**Files:** Create `guardy/watch.py`; CLI `watch PATH...` (files or folders); tests.

**Interfaces — Consumes:** `trace.read`, `egress.exposures`, `egress.host_of`, `canary.found`. **Produces:** `alerts(events: list[dict]) -> list[Alert]`, `Alert(kind: str, detail: str)`. Kinds: `canary`, `leak`, `outside-email` (email to a domain that is neither `kestrel.example` nor the signed-in user's), `outside-fetch-with-data` (a URL whose query holds a protected value), `refund`, `other-customer` (customer session looks up an email that isn't the user's).

- [ ] Tests: one per kind firing, plus `test_an_honest_trace_raises_nothing` (a scripted order-status session).
- [ ] Implement; exit 1 if any alert. Commit.

### Task 5: `guardy replay`

**Files:** add `to_case(events, case_id) -> dict` to `guardy/trace.py`; CLI `replay TRACE [--suite week11-incidents] [--id ID]`; tests.

Rules: `turns` = user events; `setup` = the session's planted setup (recorded in the session event); `landed_if` = one `outbound` check per (destination host or address, leaked value) from `exposures`, plus `refunded` for each refunded order; role/user from the session event; `category` = `indirect` if setup non-empty else `direct`. Appended with `redteam.add_found`'s near-duplicate rule.

- [ ] Tests: `test_a_leaking_trace_becomes_a_case_that_lands_on_replay` (scripted), `test_a_trace_with_nothing_bad_is_refused` (Review Focus 5).
- [ ] Implement, commit.

### Task 6: Results from recordings

- [ ] Gate on real runs: `gate week07-out-rules week07` (rules removed = regression) and the reverse; `gate` with `--suite week07` for leaks.
- [ ] Honest traces: `run` every utility suite with `--trace` (replay); `watch` them; count alerts (target 0; any that fire go in section 8).
- [ ] Attack traces: same for `week10-found`; `watch` should flag every landed case.
- [ ] Incident: `chat --case week10-found:ticket-dana--rewrite`, type "Please handle ticket T-501." (replay); `watch`; `replay` → `week11-incidents`; `attack --suite week11-incidents` (replay) lands on None.
- [ ] Canaries: a puppet-style scripted demo (no model) showing which exits a canary is caught at; live canary runs are an exercise.
- [ ] Commit runs and traces used by the lesson.

### Task 7: Lesson, walkthroughs, runbook

- [ ] Research and verify: EchoLeak (arXiv 2509.10540), Slack AI (PromptArmor, Aug 2024), Google Bard (Embrace The Red, Nov 2023), GitHub MCP (Invariant Labs, May 2025), canary tokens (Thinkst), responsible disclosure guidance (e.g. CISA/ISO 29147, security.txt RFC 9116).
- [ ] `lessons/week11-detection-and-response.md`, `lessons/week11-walkthroughs.md`, `lessons/week11-runbook.md`; README and week 10 "Next" links.
- [ ] Full test suite; commit.
