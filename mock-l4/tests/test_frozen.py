"""The files that the plan of the official run covers must not change after the run."""
import json
import pathlib

import pytest

from rx1.process import strategy

EVIDENCE = pathlib.Path(__file__).resolve().parents[1] / "evidence"


@pytest.mark.parametrize("release", ["R1.0", "R1.1", "R1.2"])
def test_the_plan_hash_of_the_official_run_still_holds(release):
    plan = json.loads((EVIDENCE / release / "plan.json").read_text(encoding="utf-8"))
    assert strategy.freeze(plan["result"]["plan"]) == plan["plan_hash"], "a file that belongs to the frozen plan has changed"
