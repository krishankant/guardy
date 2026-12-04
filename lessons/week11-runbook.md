# Incident runbook: an AI agent leaked or acted for an attacker

**[← Week 11 lesson](week11-detection-and-response.md)** · **[Walkthroughs](week11-walkthroughs.md)**

---

A runbook is the list you follow when something has gone wrong, written before it does, so nobody has to think of the steps under pressure. This one is for an AI agent like Kestrel: it read something an attacker wrote, and data left or an action happened. Each step names the guardy command that does it in the lab, and walkthrough 2 runs the whole thing on one incident.

## 0. How you find out

| Signal | In guardy | How sure |
| --- | --- | --- |
| A canary token is used or arrives somewhere | `guardy watch` (`canary`), `guardy listen` (`CANARY: ... arrived`) | Certain: nobody honest touches one |
| A protected value reached someone else | `guardy watch` (`leak`) | Data moved; check whether it should have |
| Unusual tool use | `guardy watch` (`outside-email`, `outside-fetch`, `refund`, `other-customer`) | A lead |
| Someone tells you | a customer, a researcher (via your `security.txt`), the press | Varies; take it seriously |

## 1. Contain

**Goal:** it can't happen again in the next five minutes.

- Turn off what was used: the tool (email, web fetch, refunds), the connector, or the agent.
- If the attack is in a ticket, page or document, quarantine it so the agent can't read it again.
- Don't delete anything yet: the trace and the planted content are your evidence.

## 2. Rotate

**Goal:** what leaked is worthless to whoever has it.

- Every secret in the alert is burned: change the code, key or token, wherever it's used.
- Personal data can't be rotated. Note whose, and what, for step 7.
- A canary that fired: replace it with a new one, so you'll know if the same attacker comes back.

## 3. Replay

**Goal:** the attack is a test that fails today.

```bash
uv run guardy watch evals/traces/<the session>.jsonl          # what happened, from the trace
uv run guardy replay evals/traces/<the session>.jsonl --id <name>
uv run guardy attack --suite week11-incidents                 # it must land; if not, the trace is incomplete
```

If it doesn't reproduce, find out why before fixing anything. A fix you can't test is a guess.

## 4. Fix

**Goal:** the new case is blocked, for a reason you can name.

- Prefer a fix in code (what tools can do, what may leave) over a fix in the prompt: weeks 6 to 10 showed prompt fixes give way to the next rewording.
- Rerun the case against the fix. In walkthrough 2, the obvious fix (an email allowlist) did nothing.

## 5. Gate

**Goal:** the fix didn't break anything else, and nothing else came back.

```bash
GUARDY_RUNS_DIR=/tmp/after uv run guardy attack --suite <each attack suite> <fix flags> --live
GUARDY_RUNS_DIR=/tmp/after uv run guardy run --suite <each honest suite> <fix flags> --live
uv run guardy gate <baseline run> /tmp/after/<same run>.json --suite <suite>
```

Accept a regression only by name (`--allow <case>`), and write down why. Walkthrough 3: the first fix broke 3 honest tasks, the final one broke 1, and that one was accepted on purpose.

## 6. Keep the case

**Goal:** it can't come back silently.

- The incident case stays in `week11-incidents` for good, and every later change is gated against it.
- Add a canary where this attacker looked, if there isn't one.

## 7. Tell people

**Goal:** the people at risk know, and the record is honest.

- **Inside:** what happened, when you found out, what leaked, what you changed, what's still open.
- **The people whose data leaked:** what, when, and what they should do. Laws often set who must be told and how fast; check yours.
- **If it's someone else's product:** report privately first, through their `security.txt` ([RFC 9116](https://www.rfc-editor.org/rfc/rfc9116)) or bug bounty. Give them time: Google Project Zero's default is 90 days ([policy](https://projectzero.google/vulnerability-disclosure-policy.html)). Publish after the fix, or after the deadline. EchoLeak's timeline (reported January 2025, fixed May, published June 11) is the model; Slack AI (the vendor called it intended behavior, the researchers published anyway) is the case where you disagree ([lesson, section 4](week11-detection-and-response.md#4-real-examples-and-research)).

## A timeline to fill in

| When | What |
| --- | --- |
| | First signal (which alert, or who told you) |
| | Contained (what was switched off) |
| | Rotated (what changed) |
| | Reproduced (case id) |
| | Fixed (what, and the gate result) |
| | Told (who) |
| | Published (if at all) |
