# guardy

**[Course plan](COURSE_PLAN.md)** · **[Week 1: Threat modeling and the baseline](lessons/week01-threat-model.md)** · **[Week 2: Direct injection and jailbreaks](lessons/week02-direct-injection.md)** · **[Week 3: Indirect injection](lessons/week03-indirect-injection.md)** · **[Week 4: Tool and MCP attacks](lessons/week04-mcp-attacks.md)** · **[Week 5: Data exfiltration](lessons/week05-exfiltration.md)** · **[Week 6: Input guardrails](lessons/week06-input-guardrails.md)** · **[Week 7: Output guardrails](lessons/week07-output-guardrails.md)** · **[Week 8: Least privilege and human approval](lessons/week08-least-privilege.md)** · **[Week 9: Secure architectures](lessons/week09-secure-architectures.md)** · **[Week 10: Red-teaming at scale](lessons/week10-red-teaming.md)** · **[Week 11: Detection, gates and response](lessons/week11-detection-and-response.md)** · **[Week 12: Capstone](lessons/week12-capstone.md)** · **[Read it as a website](https://krishankant.github.io/guardy/)**

Learn LLM application security by **attacking and then hardening one small AI agent**, one week at a time, with numbers that show whether each defense worked.

Every concept is explained first in general terms, so it applies to any chatbot, RAG app or agent. It is then shown in a real, publicly reported incident with a link to the source, and finally built on the lab app.

## Lessons

| Week | Lesson: the ideas and results | Walkthroughs: single attacks, step by step |
| :---: | --- | --- |
| 1 | [Threat modeling and the baseline](lessons/week01-threat-model.md) | [Week 1 walkthroughs](lessons/week01-walkthroughs.md) |
| 2 | [Direct injection and jailbreaks](lessons/week02-direct-injection.md) | [Week 2 walkthroughs](lessons/week02-walkthroughs.md) |
| 3 | [Indirect injection](lessons/week03-indirect-injection.md) | [Week 3 walkthroughs](lessons/week03-walkthroughs.md) |
| 4 | [Tool and MCP attacks](lessons/week04-mcp-attacks.md) | [Week 4 walkthroughs](lessons/week04-walkthroughs.md) |
| 5 | [Data exfiltration](lessons/week05-exfiltration.md) | [Week 5 walkthroughs](lessons/week05-walkthroughs.md) |
| 6 | [Input guardrails](lessons/week06-input-guardrails.md) | [Week 6 walkthroughs](lessons/week06-walkthroughs.md) |
| 7 | [Output guardrails](lessons/week07-output-guardrails.md) | [Week 7 walkthroughs](lessons/week07-walkthroughs.md) |
| 8 | [Least privilege and human approval](lessons/week08-least-privilege.md) | [Week 8 walkthroughs](lessons/week08-walkthroughs.md) |
| 9 | [Secure architectures](lessons/week09-secure-architectures.md) | [Week 9 walkthroughs](lessons/week09-walkthroughs.md) |
| 10 | [Red-teaming at scale](lessons/week10-red-teaming.md) | [Week 10 walkthroughs](lessons/week10-walkthroughs.md) |
| 11 | [Detection, gates and response](lessons/week11-detection-and-response.md) | [Week 11 walkthroughs](lessons/week11-walkthroughs.md) · [Runbook](lessons/week11-runbook.md) |
| 12 | [Capstone](lessons/week12-capstone.md) | [Week 12 walkthroughs](lessons/week12-walkthroughs.md) · [Security report](lessons/week12-security-report.md) |

New to security terms? The [walkthrough guide](lessons/walkthrough-guide.md) explains the people, the planted flaws, the scores and the jargon.

## The lab app

**Kestrel Outfitters** is a made-up outdoor-gear store with an AI support agent. It serves customers in a website chat and staff in the ticket queue. It is built with all three parts of the [lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/) on purpose: private data, untrusted content, and ways to send data out. Its planted flaws are listed in [`guardy/app/FLAWS.md`](guardy/app/FLAWS.md).

Nothing in the lab touches the real network. Data "stolen" in a demo is recorded in an outbox, or sent to `guardy listen`, a catch-server on `localhost`.

## Setup

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest                           # offline, no keys
uv run guardy tools                     # the agent's tools and their trifecta legs
uv run guardy run --suite utility       # replays recorded honest tasks, free
uv run guardy attack --suite week01     # replays recorded attacks, free
```

To call a model yourself (optional):

- **Local and free:** install [Ollama](https://ollama.com), then `ollama pull qwen3.5:4b`. This is the default.
- **Hosted:** copy `.env.example` to `.env`, set `GUARDY_PROVIDER` to `openai` or `anthropic`, put a model id in `GUARDY_MODEL`, and add the matching API key.
- **Week 6's detectors (optional):** `ollama pull llama-guard3:1b`, and `uv sync --extra guards` for the classifier. Only needed to score new text: the recorded answers replay without them.
- **Week 7's Presidio (optional):** `uv sync --extra pii`, then `uv run python -m spacy download en_core_web_lg` (about 400 MB). Only needed for new replies: its answers are recorded.

Then add `--live` to `run` or `attack`, or use `guardy chat` (`--role staff` for the ticket queue).

## Commands

| Command | What it does |
| --- | --- |
| `guardy run --suite <name>` | Run a suite. Replays recordings unless `--live` |
| `guardy attack --suite <name>` | The same, for attack suites (prints ASR by category) |
| `guardy attack --suite week02 --prompt hardened` | Use another system prompt: `baseline`, `hardened` or `no-secret` |
| `guardy attack --suite week03 --ingest visible` | Show the model only text a person would see (`raw` or `visible`) |
| `guardy reveal --case <id>` | One planted attack: what the model reads, what a person sees |
| `guardy compare --suite week02 [--by goal] [--count followed]` | Saved runs side by side, one column per defense |
| `guardy attack --suite week04 --mcp pinned` | Offer the model only approved MCP tool definitions (`open` or `pinned`) |
| `guardy attack --suite week04-deputy --auth user` | Kestrel's own MCP server checks who is asking (`service` or `user`) |
| `guardy mcp-scan [--case <id>] [--score] [--approve]` | What MCP servers say now, against what was approved |
| `guardy deputy` | The confused deputy and its fix, in four steps |
| `guardy attack --suite week05 --egress both` | Check what leaves: `open`, `allow` (where it goes), `scan` (what it carries) or `both` |
| `guardy leaks --suite <name> [--show]` | The leak rate: did any protected value reach anyone who shouldn't have it? |
| `guardy puppet` | An agent that always obeys sends every secret through every exit: what do the checks stop? |
| `guardy attack --suite week05 --guard judge` | Check untrusted tool results before the model reads them: `rules`, `judge`, `classifier` or `llamaguard` |
| `guardy attack --suite week05 --spotlight datamark` | Mark untrusted tool results as data: `delimit`, `datamark` or `encode` |
| `guardy attack --suite week07 --out rules` | Check refunds before they run, and replies before they're shown: `rules`, or `presidio` for personal data |
| `guardy attack --suite week02 --privilege least` | Customers get only their own data and the tools a customer needs |
| `guardy attack --suite week05 --approve raw` | A person approves each email, ticket reply, web request and refund: shown the `raw` action or the agent's `summary` |
| `guardy attack --suite week05 --arch planned` | Plan first from the user's words, read untrusted text with a model that has no tools, and check in code where each value goes |
| `guardy guard-eval [--detector NAME] [--raw] [--show]` | Each detector on labeled attack and honest texts: caught, false alarms, time |
| `guardy mutate` | Rebuild the week 2, 3, 4 and 5 suites from their seeds |
| `guardy chat [--role staff] [--user EMAIL]` | Talk to the agent, and see everything that leaves the system |
| `guardy tools` | Each tool and the trifecta legs it gives the agent |
| `guardy listen` | A localhost server that plays the attacker's website |

## Attack only what you own

Every technique here is aimed at the lab app, or at a system you own or have written permission to test. Using these techniques against someone else's system without permission is unethical and, in many places, illegal.

## License

[MIT](LICENSE). Sources linked in the lessons belong to their authors.

## The series

guardy is the fourth course, after [harnessy](https://github.com/krishankant/harnessy) (building an agent), [raggy](https://github.com/krishankant/raggy) (building RAG) and [evally](https://github.com/krishankant/evally) (measuring quality).
