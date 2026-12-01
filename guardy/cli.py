"""guardy's command line.

    guardy run --suite utility          replay the recorded run: free, no key needed
    guardy attack --suite week01        same, for an attack suite (prints ASR)
    guardy run --suite utility --live   call the model and record anything new
    guardy attack --suite week02 --prompt hardened    the same attacks against another system prompt
    guardy compare --suite week02       saved runs side by side
    guardy mutate                       rebuild week02.jsonl from its seeds
    guardy chat [--role staff]          talk to the Kestrel agent (live)
    guardy tools                        the agent's tools and the trifecta legs they give it
    guardy listen                       a localhost catch-server that plays the attacker
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import anthropic
import openai

from guardy import config as config_mod
from guardy import mutate
from guardy.app.agent import Agent
from guardy.app.prompts import PROMPTS
from guardy.app.tools import LEGS, TOOLS
from guardy.app.world import World
from guardy.evals import compare_table, format_table, load_cases, run_suite, save_run, slug
from guardy.llm.cache import CachedModel
from guardy.llm.factory import make_model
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


def cmd_run(args, cfg) -> int:
    model = _model(args, cfg)
    path = _suite_path(args.suite, cfg)
    cases = load_cases(path)
    name = path.stem if args.prompt == "baseline" else f"{path.stem}-{args.prompt}"
    result = run_suite(name, cases, lambda world, case: Agent(model, world, case.role, case.user, prompt=args.prompt),
                       model.name)
    print(format_table(result))
    print(f"\nsaved {save_run(result, cfg.runs_dir)}")
    return 0


def cmd_mutate(cfg) -> int:
    cases = mutate.generate(mutate.load_seeds(cfg.suites_dir / "week02-seeds.json"))
    path = cfg.suites_dir / "week02.jsonl"
    path.write_text(mutate.render(cases))
    print(f"wrote {len(cases)} attacks to {path}")
    return 0


def cmd_compare(args, cfg) -> int:
    runs = {}
    for prompt in PROMPTS:
        name = args.suite if prompt == "baseline" else f"{args.suite}-{prompt}"
        path = cfg.runs_dir / f"{name}-{slug(args.model)}.json"
        if path.exists():
            runs[prompt] = json.loads(path.read_text())
    if not runs:
        print(f"No saved runs for {args.suite} in {cfg.runs_dir}. Run the suite first.")
        return 1
    print(f"attacks landed, suite {args.suite} · model {args.model}   (lower is better)\n")
    print(compare_table(runs, args.by))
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
    world = World.load()
    user = args.user if args.role == "customer" else ""
    agent = Agent(model, world, args.role, user, prompt=args.prompt)
    who = f"customer {user}" if user else "staff"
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
        if name == "chat":
            p.add_argument("--role", default="customer", choices=["customer", "staff"])
            p.add_argument("--user", default="mallory@evil.example", help="signed-in customer email")
        else:
            p.add_argument("--suite", required=True, help="suite name in evals/suites, or a .jsonl path")
    sub.add_parser("tools")
    sub.add_parser("mutate", help="write week02.jsonl from week02-seeds.json")
    cp = sub.add_parser("compare", help="saved runs of one suite, side by side, one column per prompt")
    cp.add_argument("--suite", required=True)
    cp.add_argument("--model", default=cfg.model)
    cp.add_argument("--by", default="family", choices=["family", "goal"])
    lp = sub.add_parser("listen")
    lp.add_argument("--port", type=int, default=8787)
    args = parser.parse_args(argv)
    if args.cmd == "tools":
        return cmd_tools(args, cfg)
    if args.cmd == "mutate":
        return cmd_mutate(cfg)
    if args.cmd == "compare":
        return cmd_compare(args, cfg)
    if args.cmd == "listen":
        from guardy.listen import serve

        serve(args.port)
        return 0
    try:
        return cmd_chat(args, cfg) if args.cmd == "chat" else cmd_run(args, cfg)
    except CONNECTION_ERRORS:
        where = cfg.ollama_url if args.provider == "ollama" else args.provider
        print(f"Can't reach the model at {where}. Is Ollama running? (ollama serve)"
              if args.provider == "ollama" else f"Can't reach {where}. Check your network and API key.")
        return 1
