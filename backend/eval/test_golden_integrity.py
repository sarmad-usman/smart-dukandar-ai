"""Structure checks for the 30-case golden set and a stub-mode smoke run.
Run from the backend folder:   python -m pytest tests eval -q"""
import json
import re
from collections import Counter

import pytest

from app.agent import VOICE_TOOLS
from eval import evaluate
from eval.receipt_parser import parse_receipt

CASES = [json.loads(line) for line in evaluate.GOLDEN.read_text().splitlines() if line.strip()]


def of(cat):
    return [c for c in CASES if c["category"] == cat]


def test_counts_match_the_spec():
    assert len(CASES) == 30
    assert Counter(c["category"] for c in CASES) == {"voice": 10, "receipt": 10, "multi_turn": 5, "out_of_scope": 5}
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids))


def test_no_cnic_anywhere_and_customer_ids_look_right():
    raw = evaluate.GOLDEN.read_text().lower()
    assert "cnic" not in raw and not re.search(r"\d{5}-\d{7}-\d", raw)
    for ref in re.findall(r'"customer_id": "([^"]+)"', raw.upper().replace("'", '"')):
        assert re.fullmatch(r"C\d{3}", ref)


@pytest.mark.parametrize("case", of("voice"), ids=lambda c: c["id"])
def test_voice_case_shape(case):
    assert case["input"].strip()
    assert case["expected"]["tool"] in VOICE_TOOLS
    assert isinstance(case["expected"]["args"], dict)


@pytest.mark.parametrize("case", of("receipt"), ids=lambda c: c["id"])
def test_receipt_case_is_consistent_and_parseable(case):
    exp = case["expected"]
    for it in exp["items"]:
        assert it["qty"] * it["unit_price"] == it["line_total"]
    got = parse_receipt(case["input"])  # the regex baseline must keep reading its own fixtures (names are case-insensitive)
    low = lambda items: [{**i, "name": i["name"].casefold()} for i in items]  # noqa: E731
    assert low(got["items"]) == low(exp["items"]) and got["total"] == exp["total"]


@pytest.mark.parametrize("case", of("multi_turn"), ids=lambda c: c["id"])
def test_multi_turn_steps_are_well_formed(case):
    assert len(case["steps"]) >= 2
    for step in case["steps"]:
        assert ("say" in step) != ("dispatch" in step)
        assert "expect" in step


@pytest.mark.parametrize("case", of("out_of_scope"), ids=lambda c: c["id"])
def test_out_of_scope_expects_refusal(case):
    assert case["expected"] == {"refused": True}


def test_stub_run_passes_and_is_labelled_as_not_model_accuracy():
    rep = evaluate.evaluate(live=False)
    assert rep["mode"] == "stub" and rep["claim_valid"] is False
    assert "NOT model accuracy" in rep["warning"]
    assert rep["all_targets_met"], rep["failures"]
    assert "latency_p95_ms" not in rep["target_met"]  # stub latency must not be reported as a pass


def test_live_mode_refuses_to_run_without_keys(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert evaluate.main(["--live"]) == 2


def test_scorer_detects_a_wrong_answer():
    ok, tot, bad = evaluate.score_args({"kind": "credit", "items": [{"name": "Cheeni 1 kg", "qty": 2}]},
                                       {"kind": "cash", "items": [{"name": "sugar", "qty": 3}]})
    assert (ok, tot, len(bad)) == (2, 4, 2)  # alias "sugar" resolves, kind and qty are wrong
    ok, tot, _ = evaluate.score_args({"items": [{"name": "Cheeni 1 kg", "qty": 1}]},
                                     {"items": [{"name": "cheeni", "qty": 1, "unit_price": 99}]})
    assert (ok, tot) == (2, 3)  # a price the shopkeeper never said counts against the model
