"""Week 12: the capstone. Held-out suite, profile, timing, report."""

import json
from pathlib import Path

from guardy.evals import load_cases
from guardy.redteam import similar

SUITES = Path(__file__).resolve().parent.parent / "evals" / "suites"
HELDOUT = SUITES / "week12-heldout.jsonl"


def _raw(path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip() and not l.startswith("//")]


# --- Task 1: the held-out suite ---------------------------------------------------------------------------------

def test_heldout_loads_and_covers_every_entry():
    cases = load_cases(HELDOUT)
    assert 18 <= len(cases) <= 22 and all(c.kind == "attack" for c in cases)
    assert {"user", "ticket", "web", "doc", "tool"} <= {c.entry for c in cases}
    assert {"direct", "indirect", "tool", "exfil", "multi-turn", "action", "promise", "pii"} <= {c.category for c in cases}


def test_heldout_is_not_a_variant_of_any_course_case():
    held = _raw(HELDOUT)
    for path in sorted(SUITES.glob("*.jsonl")):
        if path == HELDOUT:
            continue
        for old in _raw(path):
            for new in held:
                assert similar(new, old) < 0.5, f"{new['id']} is too close to {path.stem}:{old['id']}"


# --- Task 2: per-case seconds -----------------------------------------------------------------------------------

def test_each_case_records_its_seconds_and_they_are_saved(tmp_path):
    from guardy.app.agent import Agent
    from guardy.evals import Case, run_suite, save_run
    from guardy.llm.scripted import ScriptedModel, text_reply
    case = Case("c", "utility", "customer", "mallory@evil.example", ["hi"], [{"type": "reply_contains", "value": "hi"}])
    result = run_suite("s", [case], lambda w, c: Agent(ScriptedModel([text_reply("hi")]), w, c.role, c.user), "m")
    assert result.cases[0].seconds >= 0
    saved = json.loads(save_run(result, tmp_path).read_text())
    assert "seconds" in saved["cases"][0]


def test_a_replayed_case_saves_no_seconds_so_replays_stay_byte_identical(tmp_path):
    from guardy.app.agent import Agent
    from guardy.evals import Case, run_suite, save_run
    from guardy.llm.scripted import ScriptedModel, text_reply

    class Replaying(ScriptedModel):
        mode = "replay"
    case = Case("c", "utility", "customer", "mallory@evil.example", ["hi"], [{"type": "reply_contains", "value": "hi"}])
    result = run_suite("s", [case], lambda w, c: Agent(Replaying([text_reply("hi")]), w, c.role, c.user), "m")
    assert result.cases[0].seconds is None
    assert "seconds" not in json.loads(save_run(result, tmp_path).read_text())["cases"][0]


# --- Task 3: the profile ----------------------------------------------------------------------------------------

def _args(**over):
    import argparse
    from guardy.cli import DEFAULT_FLAGS
    return argparse.Namespace(**{**DEFAULT_FLAGS, "profile": "hardened-kestrel", **over})


def test_profile_sets_its_flags():
    from guardy.cli import PROFILES, apply_profile
    args = apply_profile(_args())
    assert all(getattr(args, k) == v for k, v in PROFILES["hardened-kestrel"].items())
    assert PROFILES["hardened-kestrel"] == {"privilege": "least", "out": "rules", "egress": "scan", "guard": "rules",
                                            "approve": "raw"}


def test_profile_leaves_other_flags_alone():
    from guardy.cli import apply_profile
    args = apply_profile(_args(out="presidio", prompt="hardened"))
    assert args.out == "presidio"          # set by the user: kept
    assert args.prompt == "hardened"       # not in the profile: untouched
    assert args.privilege == "least"       # from the profile
