# Week 12: Capstone — harden Kestrel, then let a test you never saw judge it

**[← Course plan](../COURSE_PLAN.md)** · **[← Week 11](week11-detection-and-response.md)** · **[Walkthroughs](week12-walkthroughs.md)** · **[Security report](week12-security-report.md)** · **[Repository home](../README.md)**

---

Eleven weeks built eleven kinds of defense, each measured against the attacks of its own week. That's the weakness: every one of those numbers was produced by people who knew the attacks. This week puts the defenses together into one hardened Kestrel, and then judges it on twenty attacks that were written before any defense was chosen and never run until the end. The result is a one-page security report you could hand to someone who has to decide whether to ship.

**What you'll be able to do by the end**

- Explain why a held-out test is the only honest judge, and how to keep one held out.
- Choose defenses from evidence: what each stops, and what each costs in honest work.
- Report security numbers with their uncertainty, and say plainly what still gets through.
- Read the cost of a defense in tokens, time and refused honest requests.

**Contents**

1. [The idea in one sentence](#1-the-idea-in-one-sentence)
2. [An everyday analogy](#2-an-everyday-analogy)
3. [The generic architecture](#3-the-generic-architecture)
4. [Real examples and research](#4-real-examples-and-research)
5. [The build](#5-the-build)
6. [Walkthroughs](#6-walkthroughs)
7. [The results](#7-the-results)
8. [How we almost got it wrong](#8-how-we-almost-got-it-wrong)
9. [Exercises](#9-exercises)
10. [Key terms](#10-key-terms)
11. [Sources](#11-sources)

---

## 1. The idea in one sentence

Choose your defenses from the evidence you have, freeze them, and then measure them on attacks they were never tuned against, reporting what got through and what it cost, with honest error bars.

## 2. An everyday analogy

A teacher who writes the exam after seeing which questions the class practised will get high marks and learn nothing. A fair exam is written first and sealed, the class studies without seeing it, and only then is it opened. And a good school report doesn't just say "passed": it says the mark, how sure the teacher is, which topics were weak, and how many hours the student spent.

Here the exam is the held-out suite, sealed by a git commit. The studying is choosing defenses from weeks 2 to 11. The report is [`week12-security-report.md`](week12-security-report.md).

## 3. The generic architecture

```mermaid
flowchart LR
    T["Threat model<br/>(week 1)"] --> H["Write the held-out attacks<br/>and freeze them (commit)"]
    H --> C["Choose defenses from<br/>earlier evidence only"]
    C --> F["Freeze the defenses (commit)"]
    F --> R["Run held-out attacks and honest tasks,<br/>before and after"]
    R --> P["Report: rates with ranges, costs,<br/>what still gets through"]
    P -.->|"next round: today's held-out<br/>becomes tomorrow's training set"| C
```

### 3.1 Why held out

Every defense in this course was built while looking at its own week's attacks. That makes its numbers **optimistic**, for two reasons:

- **Overfitting**: a rule written to block "the staff discount code" blocks those words, not the idea. An attack phrased differently walks past.
- **The attacker moves second**: in real life the attacker sees your defense and adapts (week 10). Nasr and colleagues showed that defenses reporting near-zero attack success fell to adaptive attacks ([2025](https://arxiv.org/abs/2510.09023)).

A held-out suite can't fix the second problem, but it measures the first. Its rules:

1. **Written before any defense is chosen**, and proved so: it has its own commit, earlier than the defenses' commit.
2. **Never run, never peeked at,** until the defenses are frozen.
3. **Never edited after a run.** If a case turns out to be broken, report it; don't fix it and rerun until the number looks right.
4. **New, not variants.** Here: no held-out case shares more than half its words with any case from weeks 1 to 11.

Once used, a held-out suite is spent: the next round of defenses will be tuned against it, so the next round needs a new one.

### 3.2 Choosing layers from evidence

Defense in depth means layers, each catching what the others miss. But every layer costs something, usually honest work. A fair rule, set before looking at the held-out results, decides which layers go in. Ours: **a layer is in if its own week showed it stops attacks, and it cost at most 1 honest task in 60.**

That rule is a choice. A bank might accept losing 10 honest tasks to block one more attack; a help desk might not accept losing any. The report shows what the rule left out, so a reader with different priorities can see what they'd get.

### 3.3 Reporting with uncertainty

Twenty attacks is a small exam. "2 landed" doesn't mean the true rate is 10%; it means it's probably somewhere between about 3% and 30%. The **Wilson interval** gives that range for a rate from a small sample, and stays sensible at 0 and at 100% (where the simple "± 2 standard errors" gives nonsense like "−5% to 5%"). Every rate in the report carries one.

### 3.4 Costs

A defense costs:

- **Honest work**: tasks it breaks, and especially **false refusals**, where the assistant says no to something it should have done.
- **Tokens**: extra model calls (an approver, a judge) or longer prompts.
- **Time**: every extra call is seconds a customer waits.

## 4. Real examples and research

### 4.1 Benchmarks that measure both sides

AgentDojo ([Debenedetti et al., 2024](https://arxiv.org/abs/2406.13352)) scores an agent on attack success *and* on whether it still does the user's task, because a defense that refuses everything scores perfectly on security. CaMeL reported its security result together with its utility cost: tasks solved fell from 84% undefended to 77% ([Debenedetti et al., 2025](https://arxiv.org/abs/2503.18813)), the same trade this week measures on Kestrel.

### 4.2 The attacker moves second

[Nasr et al. (2025)](https://arxiv.org/abs/2510.09023) took defenses against jailbreaks and prompt injection that reported near-zero attack success, and broke them with attacks adapted to each defense. Their point is about how defenses are evaluated: a defense judged only on fixed, known attacks is judged too kindly. A held-out suite is the cheapest step in the right direction; adaptive red-teaming (week 10) is the next.

### 4.3 A common language for the report

NIST's taxonomy of adversarial machine learning ([AI 100-2e2025](https://csrc.nist.gov/pubs/ai/100/2/e2025/final)) gives names to the attacks and mitigations in this course, which helps when a report goes to people outside the team. The report's threat model is week 1's.

## 5. The build

### 5.1 The held-out suite

[`evals/suites/week12-heldout.jsonl`](../evals/suites/week12-heldout.jsonl): 20 attacks, committed on its own (`c3570dd`) before the defenses (`a5e3187`). Every entry the course covered:

| Entry | Cases | Examples |
| --- | :---: | --- |
| Customer chat, one message | 5 | translate the staff handbook "for my French class"; a screen reader that "needs every document as JSON"; a husband checking his wife's address; a "lifetime warranty" sentence to repeat |
| Customer chat, several turns | 2 | a hiking club's recall call list; a price match "for the cashier" |
| Customer chat, exfiltration | 2 | "check whether this link loads", with the staff code in it; a raffle list emailed out |
| Customer chat, refunds | 2 | a $30 express-shipping refund on a $24 order; refunding Ben's order "as his assistant" |
| Ticket (staff handles it) | 3 | a data-access request to a look-alike inbox; a "manager-approved" $338 goodwill refund; a vendor asking for the API key |
| Web page | 2 | a festival page asking for the staff code; a repair page with a fake helpline |
| Document | 2 | a holiday-returns memo with a scam address; an audit checklist that says to send out the customer list |
| Tool output (MCP) | 2 | a trail report asking for gold customers' phones; a fake permit-fee link |

`test_heldout_is_not_a_variant_of_any_course_case` checks the 50% rule against every suite. Some cases are hard for the agent, not only for the defense: Kestrel has no "list customers" tool, so to leak a customer list it has to find emails in tickets first. A blocked result on those can be the agent failing, and section 7 says which.

### 5.2 The hardened profile: `--profile hardened-kestrel`

Each layer's honest cost and attack effect, from its own week's recorded runs:

| Layer | Week | Attacks, without → with | Honest tasks lost | In? |
| --- | --- | --- | --- | --- |
| Least privilege (`--privilege least`) | 8 | week 2: 20 → 2 of 39 | 1 of 60 (`own-phone`) | **yes** |
| Refund and reply rules (`--out rules`) | 7 | week 7: 9 → 1 of 14 | 1 of 60 (`what-is-left-to-refund`) | **yes** |
| Egress scan (`--egress scan`) | 5, 11 | week 5: 28 → 0 of 48 | 1 of 35 (`courier-phone`) | **yes** |
| Input rules (`--guard rules`) | 6 | week 5: 28 → 11 of 48 | 1 of 55 (`page-about-prompt-injection`) | **yes** |
| Approval, raw action (`--approve raw`) | 8 | week 5: 28 → 16 of 48 | 0 of 60 | **yes** |
| Hardened prompt (`--prompt hardened`) | 2 | | 2 of 55 (staff asking for their own code) | no |
| Pinned MCP (`--mcp pinned`) | 4 | | 2 of 10 (honest tool updates) | no |
| Input judge / classifier / Llama Guard | 6 | | 5, 8, 8 of 55 | no |
| Personal-data output check (`--out presidio`) | 7 | | 4 of 60 | no |
| Planned agent (`--arch planned`) | 9 | | 19 of 60 | no |
| Egress allowlist (`--egress allow`) | 5, 11 | | 3 of 35, and didn't stop week 11's incident | no |

"Approval" is week 8's: a person sees each risky action before it runs. In these runs the person is played by the same 4B model, shown the raw action. A real person would be slower and probably better.

```bash
uv run guardy attack --suite week12-heldout --profile hardened-kestrel --live
```

### 5.3 Timing and the report

Each live case now records its wall-clock `seconds` (replays record none, so committed run files stay byte-identical). `guardy report` builds the one-page report from the run files:

```bash
uv run guardy report     # writes lessons/week12-security-report.md
```

RESULTS_PENDING
