import yaml

from pipeline.common import ROOT
from pipeline.validate import check

GATE = yaml.safe_load((ROOT / "configs" / "gate.yaml").read_text(encoding="utf-8"))
GOOD = {"eval_version": "v1", "eval_accuracy": 0.95, "invalid_handled": 1.0, "holdout_macro_f1": 0.97}


def test_gate_passes_good_version():
    assert check(GOOD, GATE)["passed"]


def test_gate_passes_exactly_at_threshold():
    assert check({**GOOD, "eval_accuracy": 0.80}, GATE)["passed"]


def test_gate_blocks_low_accuracy():
    res = check({**GOOD, "eval_accuracy": 0.75}, GATE)
    assert not res["passed"]
    assert [c["name"] for c in res["checks"] if not c["passed"]] == ["eval_accuracy"]


def test_gate_blocks_unhandled_invalid_input():
    assert not check({**GOOD, "invalid_handled": 0.67}, GATE)["passed"]


def test_gate_blocks_other_eval_version():
    assert not check({**GOOD, "eval_version": "v0"}, GATE)["passed"]


def test_gate_blocks_broken_training():
    assert not check({**GOOD, "holdout_macro_f1": 0.5}, GATE)["passed"]
