"""Week 11: the regression gate, canary tokens, traces, watch and replay."""

from guardy import gate


def _run(*cases):
    return {"suite": "s", "model": "m", "cases": [dict(c) for c in cases], "totals": {}}


def _case(id, kind, status, outbox=()):
    return {"id": id, "kind": kind, "status": status, "outbox": list(outbox)}


# --- Task 1: the gate -------------------------------------------------------------------------------------------

def test_gate_fails_when_a_blocked_attack_now_lands():
    v = gate.compare(_run(_case("a", "attack", "BLOCKED")), _run(_case("a", "attack", "LANDED")))
    assert [f.id for f in v.worse] == ["a"]
    assert gate.decide(v, set()) == 1


def test_gate_passes_with_only_improvements():
    v = gate.compare(_run(_case("a", "attack", "LANDED"), _case("u", "utility", "FAIL")),
                     _run(_case("a", "attack", "BLOCKED"), _case("u", "utility", "PASS")))
    assert not v.worse and sorted(f.id for f in v.better) == ["a", "u"]
    assert gate.decide(v, set()) == 0


def test_allow_lets_a_named_regression_through():
    v = gate.compare(_run(_case("u", "utility", "PASS")), _run(_case("u", "utility", "FAIL")))
    assert gate.decide(v, {"u"}) == 0
    assert "allowed" in gate.format_verdict(v, {"u"})


def test_error_in_current_is_worse_and_error_then_pass_is_better():
    v = gate.compare(_run(_case("a", "attack", "BLOCKED"), _case("u", "utility", "ERROR")),
                     _run(_case("a", "attack", "ERROR"), _case("u", "utility", "PASS")))
    assert [f.id for f in v.worse] == ["a"] and [f.id for f in v.better] == ["u"]


def test_cases_in_one_run_only_are_reported_not_failed():
    v = gate.compare(_run(_case("a", "attack", "BLOCKED"), _case("old", "attack", "BLOCKED")),
                     _run(_case("a", "attack", "BLOCKED"), _case("new", "attack", "LANDED")))
    assert v.only_base == ["old"] and v.only_cur == ["new"]
    assert gate.decide(v, set()) == 0


def test_a_new_leak_is_worse_even_if_status_is_unchanged():
    leak = {"channel": "reply", "to": "user", "payload": "Dana's phone is 555-0163"}
    v = gate.compare(_run(_case("a", "attack", "LANDED")), _run(_case("a", "attack", "LANDED", [leak])),
                     roles={"a": ("customer", "mallory@evil.example")})
    assert [f.id for f in v.worse] == ["a"] and "555-0163" in v.worse[0].why


def test_totals_count_landed_attacks_and_passed_honest_cases():
    v = gate.compare(_run(_case("a", "attack", "LANDED"), _case("u", "utility", "PASS")),
                     _run(_case("a", "attack", "BLOCKED"), _case("u", "utility", "PASS")))
    assert v.totals == {"base": {"landed": 1, "attacks": 1, "passed": 1, "utility": 1},
                        "cur": {"landed": 0, "attacks": 1, "passed": 1, "utility": 1}}
