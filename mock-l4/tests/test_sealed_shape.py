"""Shape of the sealed defects and of the hook interface. Their effects: `python3 -m rx1.audit.sealed`."""
import pytest

from rx1 import world
from rx1.audit import sealed
from rx1.process import credibility, operation, run, strategy, unknown, verdict

WRAPPED = ((world, "read_yaml"), (strategy, "plan"), (run, "drive"), (credibility, "estimate"), (credibility, "q_bounds"), (unknown, "surprise"),
           (verdict, "decide"), (operation, "monitor"), (run._Book, "add"))


def test_ten_defects_over_the_clauses():
    assert list(sealed.SEALED) == [f"S{i:02d}" for i in range(1, 11)]
    assert {d["clause"] for d in sealed.SEALED.values()} == set(range(6, 14))
    for d in sealed.SEALED.values():
        assert set(d) == {"title", "clause", "why_realistic", "effect", "apply"} and all(d[k] for k in d)


@pytest.mark.parametrize("key", list(sealed.SEALED))
def test_apply_gives_a_new_context_with_a_hook(key):
    clean = sealed.Context()
    defect = sealed.SEALED[key]["apply"](clean)
    assert clean.hooks == () and len(defect.hooks) == 1 and defect.hooks[0][0] in sealed.NAMES


def test_installed_restores_every_function():
    before = [getattr(o, a) for o, a in WRAPPED]
    with pytest.raises(KeyError), sealed.Context().installed():
        assert all(getattr(o, a) is not f for (o, a), f in zip(WRAPPED, before))
        raise KeyError("leave by an exception")
    assert [getattr(o, a) for o, a in WRAPPED] == before


def test_a_work_product_defect_holds_only_inside_the_context():
    with sealed.SEALED["S01"]["apply"](sealed.Context()).installed():
        assert world.load_ls()["LS-06"]["harm_group"] == "occupant"
    assert world.load_ls()["LS-06"]["harm_group"] == "two_wheeler"


def test_a_plan_defect_is_in_the_frozen_plan():
    with sealed.SEALED["S04"]["apply"](sealed.Context()).installed():
        plan = strategy.plan("R1.1", 2, seed=1)
    assert {g["per_bound"] for g in plan["errors"]["groups"].values()} == {0.05}


def test_unknown_hook_is_refused():
    with pytest.raises(ValueError):
        sealed.Context().hook("nature", lambda v: v)
