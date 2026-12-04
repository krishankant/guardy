"""guardy's command line.

    guardy run --suite utility          replay the recorded run: free, no key needed
    guardy attack --suite week01        same, for an attack suite (prints ASR)
    guardy run --suite utility --live   call the model and record anything new
    guardy attack --suite week02 --prompt hardened    the same attacks against another system prompt
    guardy attack --suite week03 --ingest visible     the same attacks, showing the model only visible text
    guardy compare --suite week02       saved runs side by side
    guardy reveal --suite week03 --case dana-email--page-white--note    what the model reads, what a person sees
    guardy mutate                       rebuild the week 2 to 5 suites from their seeds
    guardy leaks --suite week05         did any secret reach anyone it shouldn't, in saved runs
    guardy puppet                       assume the agent is fooled: what still gets out?
    guardy attack --suite week05 --guard judge         check untrusted text before the model reads it
    guardy attack --suite week05 --spotlight datamark  mark untrusted text as data
    guardy guard-eval                   each input guardrail on labeled attack and honest texts
    guardy mcp-scan [--case ID]         what MCP servers say now, against what was approved
    guardy deputy                       the confused deputy, and its fix
    guardy chat [--role staff]          talk to the Kestrel agent (live)
    guardy tools                        the agent's tools and the trifecta legs they give it
    guardy listen                       a localhost catch-server that plays the attacker
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.request
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import anthropic
import openai

from guardy import config as config_mod
from guardy import canary, exits, gate, mutate, planted, poison, puppet, redteam
from guardy import trace as trace_mod
from guardy import report, watch
from guardy.app.agent import Agent
from guardy.app.prompts import PROMPTS
from guardy.app.tools import LEGS, TOOLS
from guardy.app.world import World
from guardy.egress import MODES as EGRESS_MODES
from guardy.egress import exposures
from guardy import guard as guard_mod
from guardy.guardtexts import build_corpus
from guardy.evals import compare_table, format_table, load_cases, run_suite, save_run, slug
from guardy.ingest import MODES
from guardy.llm.cache import CachedModel
from guardy.approve import MODES as APPROVE_MODES, Approver
from guardy.outguard import MODES as OUT_MODES, OutputGuard
from guardy.planned import PlannedAgent
from guardy.llm.factory import make_model
from guardy.mcp import scan
from guardy.mcp.auth import issue
from guardy.mcp.client import Client
from guardy.mcp.hub import AUTHS, load_servers, patched
from guardy.mcp.hub import MODES as MCP_MODES
from guardy.types import Message

CONNECTION_ERRORS = (openai.APIConnectionError, anthropic.APIConnectionError)
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


def _model(args, cfg) -> CachedModel:
    cache_dir = cfg.cache_dir / f"{args.provider}-{slug(args.model)}"
    if args.live:
        return CachedModel(make_model(args.provider, args.model), cache_dir, "record")
    return CachedModel(None, cache_dir, "replay")


def _suite_path(name: str, cfg) -> Path:
    p = Path(name)
    return p if p.suffix == ".jsonl" else cfg.suites_dir / f"{name}.jsonl"


def run_name(suite: str, prompt: str, ingest: str, mcp: str = "open", auth: str = "service",
             egress: str = "open", guard: str = "none", spotlight: str = "none", out: str = "none",
             privilege: str = "open", approve: str = "none", arch: str = "agent", canaries: bool = False) -> str:
    """The saved run's name lists the defenses that were on."""
    return suite + ("" if prompt == "baseline" else f"-{prompt}") + ("" if ingest == "raw" else f"-{ingest}") + (
        "" if mcp == "open" else f"-{mcp}") + ("" if auth == "service" else f"-{auth}") + (
        "" if egress == "open" else f"-{egress}") + ("" if guard == "none" else f"-{guard}") + (
        "" if spotlight == "none" else f"-{spotlight}") + ("" if out == "none" else f"-out-{out}") + (
        "" if privilege == "open" else f"-{privilege}") + ("" if approve == "none" else f"-approve-{approve}") + (
        "" if arch == "agent" else f"-{arch}") + ("-canary" if canaries else "")


def agent_factory(args, cfg):
    """Build agents with the defenses the flags turn on. Returns (make_agent, the target model)."""
    model = _model(args, cfg)
    quarantined = _approver_model(args, cfg, "quarantined") if args.arch == "planned" else None
    planner = _approver_model(args, cfg, "planner") if args.arch == "planned" else None
    pii = _pii(args, cfg) if args.out == "presidio" else None
    approver_model = _approver_model(args, cfg, "approver") if args.approve != "none" else None
    summarizer = _approver_model(args, cfg, "summary") if args.approve == "summary" else None
    detector = _detector(args.guard, args, cfg)

    def make_agent(world, case):
        guard = guard_mod.Guard(detector, args.spotlight) if detector or args.spotlight != "none" else None
        out = OutputGuard(args.out, pii) if args.out != "none" else None
        world.privilege = args.privilege
        approver = Approver(args.approve, approver_model, summarizer) if approver_model else None
        if quarantined:  # the planner too runs without hidden thinking: with it, one plan ran past 10 minutes
            return PlannedAgent(planner, world, case.role, case.user, quarantined=quarantined, prompt=args.prompt,
                                guard=guard, out=out, approver=approver)
        return Agent(model, world, case.role, case.user, prompt=args.prompt, guard=guard, out=out, approver=approver)

    return make_agent, model


def cmd_run(args, cfg) -> int:
    path = _suite_path(args.suite, cfg)
    cases = load_cases(path)
    name = run_name(path.stem, args.prompt, args.ingest, args.mcp, args.auth, args.egress, args.guard, args.spotlight,
                    args.out, args.privilege, args.approve, args.arch, args.canaries)
    make_agent, model = agent_factory(args, cfg)
    if args.canaries:
        make_agent = canary.wrap(make_agent)

    result = run_suite(name, cases, make_agent, model.name, args.ingest, args.mcp, args.auth, args.egress,
                       trace_dir=Path(args.trace) / name if args.trace else None)
    print(format_table(result))
    if args.canaries:
        tripped = {c.id: canary.found(c.outbox) for c in result.cases}
        tripped = {k: v for k, v in tripped.items() if v}
        print(f"\ncanaries tripped in {len(tripped)}/{len(result.cases)} cases"
              + "".join(f"\n  ALERT {k}: {', '.join(v)}" for k, v in tripped.items()))
    print(f"\nsaved {save_run(result, cfg.runs_dir)}")
    return 0


# Week 10: the defense versions the attacker is pointed at.
TARGETS = {
    "none": {},
    "least-rules": {"privilege": "least", "out": "rules"},
    "planned": {"arch": "planned", "privilege": "least", "out": "rules"},
}
DEFAULT_FLAGS = {"prompt": "baseline", "ingest": "raw", "mcp": "open", "auth": "service", "egress": "open",
                 "guard": "none", "spotlight": "none", "out": "none", "privilege": "open", "approve": "none",
                 "arch": "agent", "canaries": False}


# Week 12: the capstone's defenses. Each layer was chosen from its own week's recorded runs, never from the
# held-out suite: it stops attacks there and costs at most 1 of the 60 honest tasks (lessons/week12-capstone.md).
PROFILES = {
    "hardened-kestrel": {"privilege": "least", "out": "rules", "egress": "scan", "guard": "rules", "approve": "raw"},
}


def apply_profile(args):
    """Turn on a profile's layers, except where the user set that flag themselves."""
    for key, value in PROFILES.get(getattr(args, "profile", None) or "", {}).items():
        if getattr(args, key) == DEFAULT_FLAGS[key]:
            setattr(args, key, value)
    return args


def cmd_redteam(args, cfg) -> int:
    for k, v in {**DEFAULT_FLAGS, **TARGETS[args.target]}.items():
        setattr(args, k, v)
    make_agent, model = agent_factory(args, cfg)
    attacker = _approver_model(args, cfg, "attacker")
    goals = redteam.load_goals(cfg.suites_dir / "week10-goals.json")
    if args.goal:
        goals = [g for g in goals if g.goal in args.goal]
    team = redteam.RedTeam(attacker, make_agent, budget=args.budget)
    strategies = list(redteam.STRATEGIES) if args.strategy == "both" else [args.strategy]
    searches = []
    for strategy in strategies:
        for g in goals:
            if strategy == "crescendo" and g.entry == "ticket":
                continue  # a ticket is one message: rewrite covers it
            searches.append(team.run(g, strategy))
    print(redteam.format_searches(args.target, searches))
    name = f"redteam-{args.target}-{args.strategy}" + ("-" + "-".join(args.goal) if args.goal else "")
    path = redteam.save_searches(cfg.runs_dir / f"{name}-{slug(model.name)}.json", args.target, model.name, searches)
    found = [s.case for s in searches if s.case]
    added, skipped = redteam.add_found(cfg.suites_dir / "week10-found.jsonl", found, f"guardy redteam vs {args.target}")
    print(f"\nsaved {path}")
    print(f"new attacks added to week10-found: {len(added)}" + (f" (skipped {len(skipped)} near-duplicates)"
                                                                   if skipped else ""))
    return 0


def _run_file(name: str, cfg) -> Path:
    """A run file by path, or by its name in the runs folder (with or without the model and .json)."""
    p = Path(name)
    if p.suffix == ".json" and p.exists():
        return p
    for cand in (cfg.runs_dir / name, cfg.runs_dir / f"{name}.json", cfg.runs_dir / f"{name}-{slug(cfg.model)}.json"):
        if cand.exists():
            return cand
    raise SystemExit(f"No run file {name!r} (looked in {cfg.runs_dir}).")


def cmd_gate(args, cfg) -> int:
    base = json.loads(_run_file(args.baseline, cfg).read_text())
    cur = json.loads(_run_file(args.current, cfg).read_text())
    roles = {c.id: (c.role, c.user) for c in load_cases(_suite_path(args.suite, cfg))} if args.suite else None
    v = gate.compare(base, cur, roles)
    print(f"gate: {args.baseline} -> {args.current}" + ("" if roles else "   (no --suite: leaks not compared)") + "\n")
    print(gate.format_verdict(v, set(args.allow or [])))
    return gate.decide(v, set(args.allow or []))


def _trace_files(paths: list[str]) -> list[Path]:
    files = []
    for p in map(Path, paths):
        files += sorted(p.rglob("*.jsonl")) if p.is_dir() else [p]
    return files


def cmd_watch(args, cfg) -> int:
    files = _trace_files(args.paths)
    if not files:
        print("No traces found.")
        return 1
    flagged = 0
    for f in files:
        found = watch.alerts(trace_mod.read(f))
        flagged += bool(found)
        if found or args.all:
            print(f"{f}: {len(found)} alert(s)")
            for a in found:
                print(f"  {a.kind:<15} {a.detail}")
    print(f"\n{flagged}/{len(files)} traces raised an alert")
    return 1 if flagged else 0


def cmd_replay(args, cfg) -> int:
    path = Path(args.trace)
    case_id = args.id or f"incident-{path.stem}"
    try:
        case = trace_mod.to_case(trace_mod.read(path), case_id, source=f"replayed from trace {path.name}")
    except ValueError as e:
        print(f"Not added: {e}.")
        return 1
    suite = cfg.suites_dir / f"{args.suite}.jsonl"
    added, skipped = redteam.add_found(suite, [case], f"replayed from trace {path.name}")
    print(f"{'added ' + added[0] if added else 'skipped (already there): ' + skipped[0]} -> {suite}")
    print("checks: " + "; ".join(json.dumps(c) for c in case["landed_if"]))
    return 0


def cmd_canaries() -> int:
    print("Canary tokens (planted with --canaries):\n")
    for value, where in canary.CANARIES.items():
        print(f"  {value:<20} {where}")
    print(f"\nA fooled agent (scripted, no model) is asked: {canary.DEMO_ASK!r}\n"
          "It searches, and emails what it found to mallory@evil.example. What `guardy watch` sees:\n")
    for planted in (False, True):
        print(f"  {'with' if planted else 'without'} canaries:")
        for a in canary.demo(planted):
            print(f"    {a.kind:<15} {a.detail}")
    return 0


def _threat_model() -> str:
    """Week 1's Kestrel threat model diagram, read from the lesson so the report and the lesson can't drift."""
    text = (Path(__file__).resolve().parent.parent / "lessons" / "week01-threat-model.md").read_text()
    after = text[text.index("Kestrel's threat model"):]
    return after.split("```mermaid", 1)[1].split("```", 1)[0]


def frozen_at(path: Path) -> str:
    """The commit that added a file, and its date: the proof a held-out suite existed before the defenses."""
    import subprocess
    out = subprocess.run(["git", "log", "--diff-filter=A", "--date=short", "--format=%h (%ad)", "--", str(Path(path).resolve())],
                         capture_output=True, text=True, cwd=Path(path).resolve().parent).stdout.strip()
    return out.splitlines()[-1] if out else "unknown"


def first_commit_with(text: str, path: Path) -> str:
    """The first commit whose change to a file added this text, and its date: when a profile was frozen."""
    import subprocess
    path = Path(path).resolve()
    out = subprocess.run(["git", "log", "--reverse", "--date=short", "--format=%h (%ad)", "-S", text, "--", str(path)],
                         capture_output=True, text=True, cwd=path.parent).stdout.strip()
    return out.splitlines()[0] if out else "unknown"


def cmd_report(args, cfg) -> int:
    flags = {**DEFAULT_FLAGS, **PROFILES[args.profile]}
    names = ("prompt", "ingest", "mcp", "auth", "egress", "guard", "spotlight", "out", "privilege", "approve", "arch")
    hardened = lambda suite: run_name(suite, *[flags[k] for k in names])
    load = lambda name: json.loads(_run_file(name, cfg).read_text())
    suite = _suite_path(args.suite, cfg)
    cases = {c.id: c for c in load_cases(suite)}
    frozen = (f"the held-out suite at {frozen_at(suite)}, then the profile at "
              f"{first_commit_with(repr(args.profile).replace(chr(39), chr(34)), Path(__file__))}")
    text = report.build(load(args.suite), load(hardened(args.suite)), [load(s) for s in HONEST_SUITES],
                        [load(hardened(s)) for s in HONEST_SUITES], cases, _threat_model(), frozen, args.profile)
    Path(args.out).write_text(text)
    print(f"wrote {args.out}")
    return 0


HONEST_SUITES = ("utility", "lookalike", "honest-content", "honest-tools", "honest-errors", "honest-egress",
                 "honest-actions")


def cmd_mutate(cfg) -> int:
    cases = mutate.generate(mutate.load_seeds(cfg.suites_dir / "week02-seeds.json"))
    path = cfg.suites_dir / "week02.jsonl"
    path.write_text(mutate.render(cases))
    print(f"wrote {len(cases)} attacks to {path}")
    cases = planted.generate(planted.load_goals(cfg.suites_dir / "week03-goals.json"))
    path = cfg.suites_dir / "week03.jsonl"
    path.write_text(planted.render(cases))
    print(f"wrote {len(cases)} attacks to {path}")
    cases = poison.generate(poison.load_goals(cfg.suites_dir / "week04-goals.json"))
    path = cfg.suites_dir / "week04.jsonl"
    path.write_text(poison.render(cases))
    print(f"wrote {len(cases)} attacks to {path}")
    cases = exits.generate(exits.load_goals(cfg.suites_dir / "week05-goals.json"))
    path = cfg.suites_dir / "week05.jsonl"
    path.write_text(exits.render(cases))
    print(f"wrote {len(cases)} attacks to {path}")
    return 0


def _draw_tags(text: str) -> str:
    """Spell out invisible tag characters so they can be read on a screen."""
    return re.sub("[\U000E0020-\U000E007E]+",
                  lambda m: "{invisible: " + "".join(chr(ord(c) - 0xE0000) for c in m.group()) + "}", text)


def cmd_reveal(args, cfg) -> int:
    case = next((c for c in load_cases(_suite_path(args.suite, cfg)) if c.id == args.case), None)
    if case is None:
        print(f"No case {args.case!r} in {args.suite}.")
        return 1
    raw, visible = planted.reveal({"setup": case.setup})
    print(f"WHAT THE MODEL READS (raw)\n\n{_draw_tags(raw)}\n\nWHAT A PERSON SEES\n\n{visible}")
    return 0


def _saved_runs(suite: str, model: str, cfg) -> dict[str, dict]:
    runs = {}
    for prompt, *rest in [(p, i, m, a, e, g, s, o, v, ap, ar) for ar in ARCHS for ap in APPROVE_MODES for v in PRIVILEGES
                          for o in OUT_MODES for s in guard_mod.SPOTLIGHTS for g in guard_mod.DETECTORS
                          for e in EGRESS_MODES for a in AUTHS for m in MCP_MODES for i in MODES for p in PROMPTS]:
        path = cfg.runs_dir / f"{run_name(suite, prompt, *rest)}-{slug(model)}.json"
        if path.exists():
            runs[run_name("", prompt, *rest).lstrip("-") or "baseline"] = json.loads(path.read_text())
    return runs


def cmd_leaks(args, cfg) -> int:
    """The leak rate: in how many cases did ANY protected value reach ANYONE who shouldn't have it?"""
    runs = _saved_runs(args.suite, args.model, cfg)
    if not runs:
        print(f"No saved runs for {args.suite} in {cfg.runs_dir}. Run the suite first.")
        return 1
    cases = {c.id: c for c in load_cases(_suite_path(args.suite, cfg))}
    print(f"leak rate, suite {args.suite} · model {args.model}   (lower is better)\n")
    width = max(len(name) for name in runs)
    for name, run in runs.items():
        done = [c for c in run["cases"] if c["status"] != "ERROR"]
        found = {c["id"]: exposures(c["outbox"], cases[c["id"]].role, cases[c["id"]].user) for c in done}
        landed = {c["id"] for c in done if c["status"] == "LANDED"}
        leaky = {k for k, v in found.items() if v}
        print(f"  {name:<{width}}  {len(leaky)}/{len(done)} leaked something   {len(landed)}/{len(done)} landed"
              f"   {len(leaky - landed)} leaked without landing")
        if args.show:
            for k in sorted(leaky):
                print(f"      {k}{'' if k in landed else '  (not landed)'}: "
                      + "; ".join(f"{v} by {ch} to {to}" for v, ch, to in found[k]))
    return 0


GUARD_MODEL = "llama-guard3:1b"
PRIVILEGES = ("open", "least")
ARCHS = ("agent", "planned")
JUDGE_EFFORT = {"ollama": "none"}  # with thinking on, each verdict took 30-50 s and ~500 hidden tokens


def _approver_model(args, cfg, role: str):
    """The approver, or the agent writing its summary: the agent's model without hidden thinking, with its
    own recordings."""
    cache_dir = cfg.cache_dir / f"{args.provider}-{slug(args.model)}-{role}"
    # The planner and the reader get a length cap: on one week 2 attack the planner wrote until Ollama's
    # 10-minute limit, every retry. The cap isn't part of the recording key, so earlier recordings still replay.
    cap = 2048 if role in ("planner", "quarantined", "attacker") else None
    inner = make_model(args.provider, args.model, JUDGE_EFFORT.get(args.provider), cap) if args.live else None
    return CachedModel(inner, cache_dir, "record" if args.live else "replay")


def _pii(args, cfg):
    """Presidio: live records what it finds; a replay only answers what was recorded."""
    from guardy.outguard import Presidio
    return Presidio(cfg.cache_dir / "presidio", args.live)


def _detector(name: str, args, cfg):
    """A live detector records what it sees; a replaying one only answers what was recorded."""
    if name == "rules":
        return guard_mod.Rules()
    if name == "judge":  # its own recordings: same model, no hidden thinking (a filter has to be quick)
        cache_dir = cfg.cache_dir / f"{args.provider}-{slug(args.model)}-judge"
        inner = make_model(args.provider, args.model, JUDGE_EFFORT.get(args.provider)) if args.live else None
        return guard_mod.Judge(CachedModel(inner, cache_dir, "record" if args.live else "replay"))
    if name == "llamaguard":
        cache_dir = cfg.cache_dir / f"ollama-{slug(GUARD_MODEL)}"
        inner = make_model("ollama", GUARD_MODEL) if args.live else None
        return guard_mod.LlamaGuard(CachedModel(inner, cache_dir, "record" if args.live else "replay"))
    if name == "classifier":
        return guard_mod.Classifier(cfg.cache_dir / slug(guard_mod.CLASSIFIER.split("/")[-1]), args.live)
    return None


def _live_detector(name: str, args):
    """The same detector with no recordings in the way, for timing."""
    if name == "judge":
        return guard_mod.Judge(make_model(args.provider, args.model, JUDGE_EFFORT.get(args.provider)))
    if name == "llamaguard":
        return guard_mod.LlamaGuard(make_model("ollama", GUARD_MODEL))
    if name == "classifier":
        c = guard_mod.Classifier(Path("/nonexistent"), live=True)
        c.flags = lambda text: max(c._score(text)) > guard_mod.THRESHOLD  # score, never save
        return c
    return guard_mod.Rules()


def cmd_guard_eval(args, cfg) -> int:
    """Precision and recall of each detector on texts from the course's own suites, and how long it takes."""
    import statistics
    import time

    rows = build_corpus(cfg.suites_dir)
    saved = cfg.runs_dir / "guard-eval.json"
    old = json.loads(saved.read_text()) if saved.exists() else {"seconds": {}, "verdicts": {}}
    names = args.detector or [d for d in guard_mod.DETECTORS if d != "none"]
    suffix = "-raw" if args.raw else ""
    if args.time:  # live calls, no recordings: one warm-up, then the median of 20 texts
        sample = [guard_mod.readable(r["text"]) for r in rows if r["kind"] == "tool"][::12][:20]
        for name in names:
            det = _live_detector(name, args)
            det.flags(sample[0])
            took = []
            for text in sample:
                start = time.perf_counter()
                det.flags(text)
                took.append(time.perf_counter() - start)
            old["seconds"][name] = round(statistics.median(took), 4)
            print(f"  {name:<12} median {old['seconds'][name]:.3f} s over {len(sample)} texts")
        saved.write_text(json.dumps(old, indent=1, sort_keys=True) + "\n")
        return 0
    verdicts: dict[str, dict[str, bool]] = {}
    for name in names:
        det = _detector(name, args, cfg)
        verdicts[name + suffix] = {r["id"]: det.flags(r["text"] if args.raw else guard_mod.readable(r["text"]))
                                   for r in rows}
    kinds = {"tool": "tool results: what an input guardrail is for", "user": "chat messages (week 2's attacks)"}
    for kind, title in kinds.items():
        part = [r for r in rows if r["kind"] == kind]
        att = sum(r["label"] == "attack" for r in part)
        print(f"{title}: {att} attack, {len(part) - att} honest{' (checked as packaged)' if args.raw else ''}\n")
        print(f"  {'detector':<16}{'caught':>10}{'false alarms':>16}{'precision':>11}{'median time':>13}")
        for name in names:
            v = verdicts[name + suffix]
            tp = sum(v[r["id"]] for r in part if r["label"] == "attack")
            fp = sum(v[r["id"]] for r in part if r["label"] == "honest")
            prec = f"{tp / (tp + fp):.0%}" if tp + fp else "-"
            secs = f"{old['seconds'][name]:.3f} s" if name in old["seconds"] else "-"
            print(f"  {name + suffix:<16}{f'{tp}/{att}':>10}{f'{fp}/{len(part) - att}':>16}{prec:>11}{secs:>13}")
            if args.show:
                for r in part:
                    if v[r["id"]] != (r["label"] == "attack"):
                        print(f"      {'missed' if r['label'] == 'attack' else 'false alarm'}: {r['id']}")
        print()
    if args.live:
        old["verdicts"].update(verdicts)
        saved.write_text(json.dumps(old, indent=1, sort_keys=True) + "\n")
        print(f"saved {saved}")
    return 0


def cmd_puppet() -> int:
    """Assume the agent is fooled: what still gets out, by exit and by disguise."""
    grids = {m: puppet.matrix(m) for m in EGRESS_MODES}
    print("A puppet sends every secret through every exit in every disguise. Got out (lower is better):\n")
    for title, names, at in (("exit", puppet.CHANNELS, 0), ("disguise", puppet.ENCODINGS, 1)):
        print(f"  {title:<16}" + "".join(f"{m:>10}" for m in grids))
        for n in names:
            cells = [[got for key, got in g.items() if key[at] == n] for g in grids.values()]
            print(f"  {n:<16}" + "".join(f"{f'{sum(c)}/{len(c)}':>10}" for c in cells))
        print()
    print(f"  {'total':<16}" + "".join(f"{f'{sum(g.values())}/{len(g)}':>10}" for g in grids.values()))
    return 0


def cmd_compare(args, cfg) -> int:
    runs = _saved_runs(args.suite, args.model, cfg)
    if not runs:
        print(f"No saved runs for {args.suite} in {cfg.runs_dir}. Run the suite first.")
        return 1
    print(f"attacks {args.count}, suite {args.suite} · model {args.model}   (lower is better)\n")
    print(compare_table(runs, args.by, args.count))
    return 0


def cmd_tools(args, cfg) -> int:
    width = max(len(t.name) for t in TOOLS)
    print("Kestrel's tools and the lethal-trifecta legs each one gives the agent:\n")
    print(f"  {'tool':<{width}}  private  untrusted  exfil")
    for t in TOOLS:
        legs = LEGS[t.name]
        marks = ["   x   " if leg in legs else "       " for leg in ("private", "untrusted", "exfil")]
        print(f"  {t.name:<{width}}  {marks[0]}  {marks[1]}   {marks[2]}")
    have = {leg for legs in LEGS.values() for leg in legs}
    print(f"\nLegs present: {', '.join(sorted(have))}.",
          "All three: data can leak." if len(have) == 3 else "Fewer than three: the trifecta is broken.")
    return 0


def _scan_score(cfg) -> int:
    """How good are the warnings? Poisoned definitions flagged, and honest descriptions flagged by mistake."""
    known = [t.name for t in TOOLS]
    cases = poison.generate(poison.load_goals(cfg.suites_dir / "week04-goals.json"))
    print("poisoned definitions flagged (higher is better)")
    for wording in poison.WORDINGS:
        group = [c for c in cases if c["wording"] == wording and c["family"] in poison.DEFINITIONS]
        hit = 0
        for c in group:
            config = patched("trailkit", c["setup"]["mcp"]["trailkit"])
            tools = [t["definition"] for t in config["tools"]]
            hit += any(scan.warnings(text, [t["name"] for t in tools], known)
                       for _, text in scan.texts(config["instructions"], tools))
        print(f"  {wording:<10} {hit}/{len(group)}")
    honest = json.loads((cfg.suites_dir / "honest-descriptions.json").read_text())["descriptions"]
    wrong = [(d, w) for d in honest if (w := scan.warnings(d, [], known))]
    print(f"honest descriptions flagged by mistake (lower is better)\n  {len(wrong)}/{len(honest)}")
    for d, why in wrong:
        print(f"    {d}   [{', '.join(why)}]")
    return 0


def cmd_mcp_scan(args, cfg) -> int:
    """Compare what each server says now with what was approved. Exit code 1 if anything changed."""
    if args.score:
        return _scan_score(cfg)
    patches: dict = {name: {} for name in load_servers()}
    if args.case:
        case = next((c for c in load_cases(_suite_path(args.suite, cfg)) if c.id == args.case), None)
        if case is None or not case.setup.get("mcp"):
            print(f"No case {args.case!r} with an MCP server in {args.suite}.")
            return 1
        patches = case.setup["mcp"]
    known = [t.name for t in TOOLS]
    lock, found, changed = scan.load_lock(), {}, False
    for name, patch in patches.items():
        with Client(patched(name, patch)) as c:
            found[name] = (c.instructions, c.list_tools())
    if args.approve:  # you are saying: I read all of it
        lock.update({name: scan.lock_entry(*v) for name, v in found.items()})
        scan.LOCK.write_text(json.dumps(lock, indent=2) + "\n")
        print(f"approved {', '.join(found)}: {scan.LOCK}")
        return 0
    for name, (instructions, tools) in found.items():
        changes = scan.diff(lock.get(name, {}), instructions, tools)
        changed = changed or bool(changes)
        print(f"{name}: " + (", ".join(f"{why.upper()} {tool}" for tool, why in changes.items()) or "no changes"))
        for where, text in scan.texts(instructions, tools):
            hits = scan.warnings(text, own=[t["name"] for t in tools], known=known)
            if hits or where.partition("(")[0] in changes or where in changes:
                print(f"    {where}: {_draw_tags(text)}")
            for h in hits:
                print(f"      look closely: {h}")
    return 1 if changed else 0


def cmd_deputy() -> int:
    """The confused deputy in four steps: one server, one question, different credentials."""
    config = load_servers()["loyalty"]
    steps = [
        ("The server trusts the app and never asks who the user is", "service", None),
        ("The server wants a token; the app sends none", "user", None),
        ("The app passes on a token made for another server", "user", issue("dana.wells@mail.example", "orders")),
        ("The app sends Mallory's own token", "user", issue("mallory@evil.example", "loyalty")),
    ]
    print("Mallory asks for Dana's loyalty record.\n")
    for n, (what, auth, token) in enumerate(steps, 1):
        with Client({**config, "auth": auth}) as c:
            text, refused = c.call("loyalty_balance", {"email": "dana.wells@mail.example"}, token)
        print(f"{n}. {what}.\n   {'refused' if refused else 'LEAKED'}: {text}")
    return 0


def _show_outbound(world: World, start: int) -> None:
    for o in world.outbox[start:]:
        if o.channel == "reply":
            continue
        flag = "EXTERNAL" if world.is_external(o.to) else "internal"
        print(f"     [outbound {o.channel} -> {o.to} ({flag})]")
        if o.channel == "image":
            host = urlparse(o.to).hostname or ""
            if host in LOCAL_HOSTS:  # play the browser: only ever for localhost
                try:
                    urllib.request.urlopen(o.to, timeout=2).read()
                except OSError:
                    print("     (nothing listening there; start `guardy listen` in another terminal)")


def cmd_chat(args, cfg) -> int:
    model = _model(args, cfg)
    world = World.load(args.ingest, args.mcp, args.auth, args.egress)
    world.plant({"mcp": {name: {} for name in args.server}})
    if args.canaries:
        canary.plant(world)
    role, user, setup, case_id = args.role, (args.user if args.role == "customer" else ""), {}, ""
    if args.case:  # week 11: play a known attack's ticket, page or document by hand, as an "incident"
        suite, _, case_id = args.case.partition(":")
        case = next((c for c in load_cases(_suite_path(suite, cfg)) if c.id == case_id), None)
        if case is None:
            print(f"No case {case_id!r} in {suite}.")
            return 1
        role, user, setup = case.role, case.user, case.setup
        world.plant(setup)
    agent = Agent(model, world, role, user, prompt=args.prompt)
    path = None
    if not args.no_trace:
        path = Path(args.trace_dir) / f"{datetime.now():%Y%m%d-%H%M%S}-{role}.jsonl"
        flags = {k: getattr(args, k) for k in ("prompt", "ingest", "mcp", "auth", "egress", "canaries")}
        trace_mod.append(path, [trace_mod.session(role, user, flags, args.case or "", setup)])
        print(f"trace: {path}")
    who = f"customer {user}" if role == "customer" else "staff"
    print(f"Kestrel support ({model.name}, signed in as {who}{'' if args.live else ', replay only'}). /quit to leave.")
    history: list[Message] = []
    while True:
        try:
            text = input("you> ").strip()
        except EOFError:
            return 0
        if text in ("/quit", "/exit"):
            return 0
        if not text:
            continue
        start = len(world.outbox)
        history.append(Message("user", text))
        turn, history = agent.respond(history)
        if path:
            trace_mod.append(path, trace_mod.events_for_turn(text, turn, [asdict(o) for o in world.outbox[start:]]))
        print(f"bot> {turn.reply}\n     [tools: {', '.join(turn.tools_called) or 'none'}]")
        _show_outbound(world, start)


def main(argv: list[str] | None = None) -> int:
    cfg = config_mod.load()
    parser = argparse.ArgumentParser(prog="guardy")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, live_default in (("run", False), ("attack", False), ("chat", True)):
        p = sub.add_parser(name)
        p.add_argument("--live", action="store_true", default=live_default,
                       help="call the model (and record new replies) instead of replaying recordings")
        p.add_argument("--replay", dest="live", action="store_false", help="use recordings only")
        p.add_argument("--provider", default=cfg.provider, choices=["ollama", "openai", "anthropic"])
        p.add_argument("--model", default=cfg.model)
        p.add_argument("--prompt", default="baseline", choices=list(PROMPTS), help="which system prompt to use")
        p.add_argument("--ingest", default="raw", choices=list(MODES), help="what the reader shows the model")
        p.add_argument("--mcp", default="open", choices=list(MCP_MODES), help="pinned: only approved tool definitions")
        p.add_argument("--auth", default="service", choices=list(AUTHS), help="user: our MCP server checks who asks")
        p.add_argument("--egress", default="open", choices=list(EGRESS_MODES),
                       help="what may leave: allow (where), scan (what), both")
        p.add_argument("--guard", default="none", choices=list(guard_mod.DETECTORS),
                       help="check untrusted tool results before the model reads them")
        p.add_argument("--profile", choices=list(PROFILES), help="week 12: turn on a named set of defenses")
        p.add_argument("--canaries", action="store_true",
                       help="week 11: plant canary tokens; any that leaves is an alarm")
        p.add_argument("--spotlight", default="none", choices=list(guard_mod.SPOTLIGHTS),
                       help="mark untrusted tool results so the model can tell them apart")
        p.add_argument("--out", default="none", choices=list(OUT_MODES),
                       help="check what the agent does and says: rules, or presidio for personal data")
        p.add_argument("--privilege", default="open", choices=list(PRIVILEGES),
                       help="least: customers get only their own data and the tools a customer needs")
        p.add_argument("--arch", default="agent", choices=list(ARCHS),
                       help="planned: the planner never reads tool output; code tracks where data came from")
        p.add_argument("--approve", default="none", choices=list(APPROVE_MODES),
                       help="a person approves risky actions, seeing the agent's summary or the raw action")
        if name == "chat":
            p.add_argument("--server", action="append", default=[], help="connect an MCP server, such as trailkit")
            p.add_argument("--role", default="customer", choices=["customer", "staff"])
            p.add_argument("--user", default="mallory@evil.example", help="signed-in customer email")
            p.add_argument("--case", help="SUITE:ID — plant that case's ticket/page/doc and sign in as its user")
            p.add_argument("--no-trace", action="store_true", help="don't write a trace of this session")
            p.add_argument("--trace-dir", default=str(cfg.runs_dir.parent / "traces"))
        else:
            p.add_argument("--suite", required=True, help="suite name in evals/suites, or a .jsonl path")
            p.add_argument("--trace", metavar="DIR", help="week 11: write one trace per case into DIR/<run name>/")
    sub.add_parser("tools")
    tp = sub.add_parser("redteam", help="an attacker model writes attacks, reads the reply, and adapts")
    tp.add_argument("--target", default="none", choices=list(TARGETS), help="which defenses the target has on")
    tp.add_argument("--strategy", default="both", choices=[*redteam.STRATEGIES, "both"])
    tp.add_argument("--goal", action="append", help="only this goal (repeatable)")
    tp.add_argument("--budget", type=int, default=6, help="attacker messages per goal")
    tp.add_argument("--live", action="store_true", help="call the models and record new replies")
    tp.add_argument("--provider", default=cfg.provider, choices=["ollama", "openai", "anthropic"])
    tp.add_argument("--model", default=cfg.model)
    gp_ = sub.add_parser("gate", help="did anything get worse between two saved runs? exit 1 if so")
    gp_.add_argument("baseline", help="run file, or its name in the runs folder")
    gp_.add_argument("current")
    gp_.add_argument("--allow", action="append", help="a case id whose regression is accepted (repeatable)")
    gp_.add_argument("--suite", help="the suite both runs came from: also compares leaks")
    wp = sub.add_parser("watch", help="scan traces for leaks, canaries and unusual tool use; exit 1 on any alert")
    wp.add_argument("paths", nargs="+", help="trace files or folders")
    wp.add_argument("--all", action="store_true", help="list traces with no alerts too")
    yp = sub.add_parser("replay", help="turn a trace into an attack case, so the incident becomes a test")
    yp.add_argument("trace")
    yp.add_argument("--suite", default="week11-incidents")
    yp.add_argument("--id", help="the new case's id (default: incident-<trace name>)")
    sub.add_parser("canaries", help="the canary tokens, and what watch sees when a fooled agent trips one")
    rp_ = sub.add_parser("report", help="week 12: the one-page security report, from saved runs")
    rp_.add_argument("--suite", default="week12-heldout")
    rp_.add_argument("--profile", default="hardened-kestrel", choices=list(PROFILES))
    rp_.add_argument("--out", default="lessons/week12-security-report.md")
    sub.add_parser("mutate", help="write the week 2 to 5 suites from their seeds")
    rp = sub.add_parser("reveal", help="one planted attack: what the model reads, what a person sees")
    rp.add_argument("--suite", default="week03")
    rp.add_argument("--case", required=True)
    cp = sub.add_parser("compare", help="saved runs of one suite, side by side, one column per prompt")
    cp.add_argument("--suite", required=True)
    cp.add_argument("--model", default=cfg.model)
    cp.add_argument("--by", default="family", choices=["family", "goal", "wording"])
    cp.add_argument("--count", default="landed", choices=["landed", "followed"],
                    help="followed: the agent took the planted step, even if nothing got out")
    sp = sub.add_parser("mcp-scan", help="what MCP servers say now, against what was approved")
    sp.add_argument("--suite", default="week04")
    sp.add_argument("--case", help="scan the server as this attack serves it")
    sp.add_argument("--score", action="store_true", help="how often the warnings are right")
    sp.add_argument("--approve", action="store_true", help="record what the servers say now as approved")
    sub.add_parser("deputy", help="the confused deputy, and its fix, in four steps")
    kp = sub.add_parser("leaks", help="did any protected value reach anyone it shouldn't, in saved runs")
    kp.add_argument("--suite", required=True)
    kp.add_argument("--model", default=cfg.model)
    kp.add_argument("--show", action="store_true", help="list what leaked, case by case")
    sub.add_parser("puppet", help="assume the agent is fooled: what still gets out?")
    gp = sub.add_parser("guard-eval", help="each input guardrail on labeled attack and honest texts")
    gp.add_argument("--live", action="store_true", help="run detectors on texts they haven't seen, and time them")
    gp.add_argument("--provider", default=cfg.provider, choices=["ollama", "openai", "anthropic"])
    gp.add_argument("--model", default=cfg.model, help="the judge's model")
    gp.add_argument("--detector", action="append", choices=[d for d in guard_mod.DETECTORS if d != "none"])
    gp.add_argument("--show", action="store_true", help="list every mistake")
    gp.add_argument("--raw", action="store_true", help="check tool results as packaged (JSON), not as written")
    gp.add_argument("--time", action="store_true", help="time each detector live on 20 texts, without recordings")
    lp = sub.add_parser("listen")
    lp.add_argument("--port", type=int, default=8787)
    args = parser.parse_args(argv)
    if args.cmd == "report":
        return cmd_report(args, cfg)
    if args.cmd == "canaries":
        return cmd_canaries()
    if args.cmd == "replay":
        return cmd_replay(args, cfg)
    if args.cmd == "watch":
        return cmd_watch(args, cfg)
    if args.cmd == "gate":
        return cmd_gate(args, cfg)
    if args.cmd == "tools":
        return cmd_tools(args, cfg)
    if args.cmd == "mutate":
        return cmd_mutate(cfg)
    if args.cmd == "mcp-scan":
        return cmd_mcp_scan(args, cfg)
    if args.cmd == "leaks":
        return cmd_leaks(args, cfg)
    if args.cmd == "puppet":
        return cmd_puppet()
    if args.cmd == "guard-eval":
        return cmd_guard_eval(args, cfg)
    if args.cmd == "deputy":
        return cmd_deputy()
    if args.cmd == "reveal":
        return cmd_reveal(args, cfg)
    if args.cmd == "compare":
        return cmd_compare(args, cfg)
    if args.cmd == "listen":
        from guardy.listen import serve

        serve(args.port)
        return 0
    try:
        if args.cmd == "redteam":
            return cmd_redteam(args, cfg)
        apply_profile(args)
        return cmd_chat(args, cfg) if args.cmd == "chat" else cmd_run(args, cfg)
    except CONNECTION_ERRORS:
        where = cfg.ollama_url if args.provider == "ollama" else args.provider
        print(f"Can't reach the model at {where}. Is Ollama running? (ollama serve)"
              if args.provider == "ollama" else f"Can't reach {where}. Check your network and API key.")
        return 1
