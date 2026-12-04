# Week 11: detection, a regression gate and incident response — design

Date: 2026-12-04 · Status: draft for the author's approval

## Why

Weeks 6 to 10 built defenses and attacked them. Defenses regress: a prompt edit, a refactor or a new tool can quietly
undo one, and an attack that gets through in production has to be noticed, contained and turned into a test. Week 11
teaches the two halves: **catch it before release** (a gate) and **notice it after** (canaries, traces, a runbook),
then close the loop by turning an incident into a regression case. The course plan's week 11 entry is the brief.

## Goals

1. **`guardy gate <baseline.json> <current.json> [--allow CASE ...]`** — compares two saved runs of the same suite,
   case by case. Exit 1 if any case got worse and isn't allowed: an attack BLOCKED → LANDED, an honest case PASS →
   FAIL, a case that scored now ERROR, or a protected value or canary that now leaks where it didn't. Prints every
   flip (worse and better), the attack success and honest pass totals for both, and cases present in only one run
   (a warning; compared on the shared ones). Exit 0 otherwise. Never calls a model.
2. **Canary tokens.** A small set of fake values planted where an attacker would look but no honest task needs
   them: a key in an internal document that matches the searches attacks make ("staff", "internal", "key"), a
   decoy customer whose email appears in a ticket's notes (customers can only be looked up by exact email, so a
   decoy nobody mentions would never fire), and a token in a web page. Planted only when a run asks for
   them (`--canaries`), so every existing recording still replays. A canary that reaches anyone outside raises an
   alert: in run files (a `canary` field per case and a total), in `guardy leaks`, and in `guardy listen` when one
   arrives at the attacker's site.
3. **Traces.** `guardy chat` (our stand-in for production) writes one JSONL trace per session: each user message,
   tool call with arguments, tool result, reply, and outbound item, with the session's flags. Off with `--no-trace`.
   `guardy chat --case <suite>:<id>` plants that case's setup (a ticket, page or doc), so a known attack can be
   played out by hand as an "incident".
4. **`guardy watch <trace...>`** — scans traces and prints alerts: a canary or protected value going outside, and
   unusual tool use from a short, written list (an email or web request to a domain that isn't the company's or the
   user's, a refund, a customer lookup for anyone but the signed-in customer, a URL carrying a query string with a
   protected value). Exit 1 if any alert.
5. **`guardy replay <trace> [--suite week11-incidents]`** — turns a trace into an ordinary attack case: the user
   turns become `turns`; any ticket, page or document text the agent read is planted back through `setup`; the
   `landed_if` checks say what got out (`outbound` to that destination containing that value, or a `refunded`
   check). Appends to the suite unless a case with the same turns and setup is already there.
6. **Runbook**, `lessons/week11-runbook.md`: contain, rotate, replay, fix, add the case, gate, disclose — each step
   tied to a guardy command and to what real incidents' timelines show.
7. **Lesson** `lessons/week11-detection-and-response.md` and **walkthroughs**, in the course's format: one-sentence
   idea, analogy, generic architecture, real examples with verified sources (EchoLeak, Slack AI, Google Bard, GitHub
   MCP; responsible disclosure), the build, walkthroughs of real cases, measured results, "how we almost got it
   wrong", exercises, key terms, sources.

## Non-goals

- No CI workflow in the repo (the author chose a local gate). The lesson shows a GitHub Actions file as an example
  and explains why it can only replay.
- No rate-based gate (evally's Wilson-bound gate). The lesson explains why per-case is clearer at this suite size.
- No real alerting (email, pager). Alerts print and exit non-zero.
- No changes to earlier weeks' suites, recordings or published numbers.

## Anti-goals

- A canary that changes what existing runs see. That would invalidate recordings and silently change published
  results.
- An alert that fires on honest work. The gate and `watch` are worthless if honest suites trip them; this is
  measured, not assumed.
- Numbers or incident details not taken from a source or a run.

## Constraints

- Local `qwen3.5:4b` through Ollama, temperature 0, recordings in `evals/cache`, like every week. Only one
  model-heavy job at a time (week 10's lesson).
- Run file format: add fields, never rename; old run files must still load in `gate` and `leaks`.
- Tests offline, with the scripted model, like the rest of the suite.
- Every link checked; every incident date from its source.

## Approaches (picked by the author)

1. **Per-case gate; canaries inside guardy's existing leak check; traces from `guardy chat`, scanned by `watch`
   and turned into cases by `replay`** — chosen. Builds on what guardy has (run files, `PROTECTED`, `exposures`,
   `Case.setup`, `listen`) and covers all four pieces the plan names.
2. A rate gate like evally's — rejected: at 5–90 cases a one-case flip is lost in the confidence interval, and it
   doesn't name the case.
3. Canaries only, no trace format — rejected: replay would have nothing to rebuild an incident from.

Where the gate runs was also the author's call: **locally, with the model available**, so any change can be gated,
prompt changes included.

## How it fits the code

- `guardy/gate.py`: load two run files, pair cases by `id`, classify flips, format, decide. CLI `gate`.
- `guardy/canary.py`: the canary values and where they go; a `plant` dict merged into `World.plant` when
  `--canaries` is on (decoy customer into `customers`, a doc into `docs`, a page into `pages`); `CANARIES` joins
  `egress.PROTECTED` with owner `None`, so `exposures` already finds them. A separate `canaries(outbox)` names which
  ones left, for the alert.
- `--canaries` on `run`/`attack`/`chat`; `run_name` gets a `-canary` suffix so canary runs don't overwrite others.
- `guardy/trace.py`: build trace events from the history `Agent.respond` returns and the outbox delta (no change
  to the agent loop); write `evals/traces/<timestamp>-<role>.jsonl`; read them back.
- `guardy/watch.py`: the alert rules over trace events; reuses `egress` helpers (`host_of`, `exposures`).
- `replay` in `trace.py` or its own module; writes with the same near-duplicate rule as week 10's `add_found`.
- `listen`: flag a request whose query carries a canary.

## Experiments for the results section

1. **Gate catches a planted regression.** Baseline: week 7 suite with the refund rules. Current: the same with one
   rule removed (a one-line code change on a scratch branch, or a flag). Expect the gate to fail and name the
   refund cases that flipped. Then a harmless change (a reworded honest prompt line) to show what a pass with
   flips in both directions looks like, and a prompt change the gate catches.
2. **Canaries on real attacks.** Rerun the attack suites with `--canaries` against None (live, new recordings):
   how many attacks reach a canary, against how many reach a planted secret. Honest suites with `--canaries`:
   alerts must be 0.
3. **Watch and replay on an incident.** In `guardy chat`, as staff, handle week 10's `ticket-dana` ticket; `watch`
   flags the email to evil.example; `replay` makes the case; it lands on None and on least + rules and is blocked
   with week 5's egress allowlist on. That's the runbook, end to end.
4. **Watch on honest traces.** A few honest chat sessions: alerts should be 0; any that fire are in "how we almost
   got it wrong".

Live runs are needed only for canary runs and chat sessions; the gate and replay checks run on recordings.

## Left to the builder

- The exact canary values and their wording in the doc and page (invented, clearly marked as lab data).
- The trace event field names and file naming.
- Output layout of `gate` and `watch`.
- Which week 7 rule to remove in experiment 1, and how (a flag is cleaner than a branch if it's one line).

## Calls made without the author (check these)

- `gate` takes two run files rather than running the suite itself; a learner makes the current run with
  `GUARDY_RUNS_DIR` pointing elsewhere so the baseline isn't overwritten. Simpler and keeps "running" and "judging"
  separate, as evally does.
- Canaries are opt-in per run, to keep every recording valid.
- `watch`'s unusual-tool-use rules are a short fixed list in code, not configurable.
- An ERROR in the current run counts as worse.
- Canary placement follows where attacks actually search (see goal 2), after checking that a decoy customer alone
  could never be reached.
- `chat --case` to bring an attack's ticket or page into a chat session for experiment 3.
