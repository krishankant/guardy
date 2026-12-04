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
