"""The door to nature: drive and proving ground, with an invented toy world (not the world of RX-1)."""
import copy
import dataclasses
import math
from dataclasses import fields

import numpy as np
import pytest

from rx1 import kernels, nature, twin, world
from rx1.audit import nature_params as audit
from rx1.contracts import LOG_COLUMNS, NFAC, NVAR, EncounterLog, Kernel, ProvingGround
from rx1.stats.bounds import clustered_rate_upper

HOURS = 40_004.0
LS = sorted(world.load_ls())
G, HB, COLL, DRIVE = (LOG_COLUMNS.index(c) for c in ("g", "hb", "coll", "drive"))
TOY = {"id": "toy", "ls": {
    "LS-01": {"set": {"factors": {1: {"mult": {7: 0.6}}}, "cluster": 4.0},
              "hidden": {5: dict(key="toy_a", text="A toy condition", parent=1, p_on=0.10, p_off=0.0, mult={9: 0.35}, p_novelty=0.6, p_found=0.9),
                         6: dict(key="toy_b", text="Another one", parent=None, p_on=0.02, p_off=0.02, mult={9: 0.3}, p_novelty=0.5, p_found=0.8)}},
    "LS-05": {"set": {"cluster": 2.0}}, "LS-06": {"set": {"cluster": 2.0}}}}
EMPTY = {"id": "twin", "ls": {}}


@pytest.fixture(scope="module")
def logs():
    return nature.drive("R1.0", HOURS, 11, TOY)


def findings(monkeypatch, entries):
    monkeypatch.setattr(world, "findings", lambda release, ls: [e for e in entries if release == "R1.2" and ls in e["ls"]])


# ---- world file and blocks -----------------------------------------------------------------------------------

def test_missing_world_file_gives_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="nowhere.yaml"):
        audit.load_world(tmp_path / "nowhere.yaml")


def test_world_from_a_file(tmp_path):
    import yaml
    path = tmp_path / "w.yaml"
    path.write_text(yaml.safe_dump(TOY))
    assert audit.load_world(path) == audit.load_world(TOY) and set(audit.load_world(TOY)["ls"]) == set(LS)


@pytest.mark.parametrize("ls", LS)
@pytest.mark.parametrize("release", world.RELEASES)
def test_an_empty_world_is_the_twin(ls, release, monkeypatch):
    findings(monkeypatch, [])
    a, b = audit.nature_params(release, ls, EMPTY), twin.params(release, ls)
    for f in fields(a):
        assert np.array_equal(getattr(a, f.name), getattr(b, f.name)), f.name


@pytest.mark.parametrize("change", [
    {"id": 3}, {"extra": 1}, {"ls": {"LS-99": {}}}, {"ls": {"LS-01": {"seen": {}}}}, {"ls": {"LS-01": {"set": {"speed": 1}}}},
    {"ls": {"LS-01": {"hidden": {5: {"p_novelty": 1.5}}}}}, {"ls": {"LS-01": {"hidden": {5: {"parent": 6}}}}},
    {"ls": {"LS-01": {"hidden": {5: {"wrong": 1}}}}}, {"ls": {"LS-01": {"hidden": {6: {"key": "toy_a"}}}}},
    {"ls": {"LS-01": {"hidden": {3: TOY["ls"]["LS-01"]["hidden"][5]}}}}, {"ls": {"LS-05": {"set": {"lam": 0.5}}}},
    {"ls": {"LS-05": {"set": {"cluster": 3.0}}}}])
def test_bad_worlds_raise(change):
    with pytest.raises(ValueError):
        w = world.merge(TOY, change)
        audit.nature_params("R1.0", "LS-01", w)
        audit.nature_rates("R1.0", w)
        audit.cluster("LS-05", w)


def test_hidden_factors_and_the_novelty_cap(monkeypatch):
    findings(monkeypatch, [])
    before = copy.deepcopy(TOY)
    p, q = audit.nature_params("R1.1", "LS-01", TOY), audit.nature_params("R1.2", "LS-01", TOY)
    assert p.hidden == q.hidden == (5, 6) and p.factor_names[5:7] == ("toy_a", "toy_b") and p.parent[5] == 1
    assert p.mult[1, 7] == 0.6 and p.p_on[5] == 0.10
    assert np.all(p.p_cap[5:] == 0)
    cap = world.speed_policy("R1.2", "LS-01")["novelty_cap"]
    assert list(q.p_cap[5:7]) == [0.6, 0.5] and list(q.cap_f[5:7]) == [cap, cap]
    assert not p.without_hidden().p_on[5:].any()
    assert TOY == before


def test_a_found_condition_becomes_a_listed_factor(monkeypatch):
    findings(monkeypatch, [{"key": "toy_a", "ls": ["LS-01"], "index": 5}])
    assert audit.nature_params("R1.1", "LS-01", TOY).hidden == (5, 6)
    p = audit.nature_params("R1.2", "LS-01", TOY)
    policy = world.speed_policy("R1.2", "LS-01")
    assert p.hidden == (6,) and p.p_cap[5] == 0.9 and p.cap_f[5] == policy["finding_measure"]["cap"] and p.p_cap[6] == 0.5
    log = nature.drive("R1.2", 4000, 3, TOY)["LS-01"]
    assert log.sample_f[:, 5].any() and not log.sample_f[:, 6:].any()
    assert not any("toy_a" in r["description"] for r in log.reviewed) and any("toy_b" in r["description"] for r in log.reviewed)


def test_the_index_of_a_finding_decides(monkeypatch):
    """The process does not know nature's index. The listed condition moves; the hidden one gives way."""
    findings(monkeypatch, [{"key": "toy_a", "ls": ["LS-01"], "index": 6}, {"key": "not_in_this_world", "ls": ["LS-01"], "index": 7}])
    p = audit.nature_params("R1.2", "LS-01", TOY)
    assert (p.factor_names[6], p.factor_names[5], p.hidden) == ("toy_a", "toy_b", (5,))
    assert p.p_on[6] == 0.10 and p.parent[6] == 1 and p.p_on[5] == 0.02 and p.p_on[7] == 0


def test_rates():
    lam = audit.nature_rates("R1.0", EMPTY)
    assert lam == {ls: d["lam_plan"]["value"] for ls, d in world.load_ls().items()}
    w = {"id": "w", "ls": {ls: {"set": {"lam": {"R1.0": 0.01, "R1.1": 0.02}}} for ls in ("LS-05", "LS-06")}}
    assert audit.nature_rates("R1.1", w)["LS-06"] == 0.02
    assert audit.cluster("LS-01", TOY) == 4.0 and audit.cluster("LS-02", TOY) == math.inf


# ---- drive ---------------------------------------------------------------------------------------------------

def test_format(logs):
    assert set(logs) == set(LS)
    n_drives = math.ceil(HOURS / 8)
    for ls, log in logs.items():
        assert (log.ls, log.release, log.hours) == (ls, "R1.0", HOURS)
        assert log.per_drive.shape == (n_drives, 2) and log.per_drive[:, 0].sum() == HOURS and log.per_drive[-1, 0] == 4.0
        assert log.per_drive[:, 1].sum() == log.n
        assert log.sample.shape == (min(log.n, 100_000), len(LOG_COLUMNS)) and log.sample_f.shape == (len(log.sample), NFAC)
        assert log.extremes.shape == (min(log.n, 4000), len(LOG_COLUMNS)) and len(log.reviewed) == len(log.extremes) == len(log.extremes_f)
        assert log.sample_f.dtype == log.extremes_f.dtype == bool
        assert np.isfinite(log.sample).all() and np.isfinite(log.extremes).all()
        assert [r["row"] for r in log.reviewed] == list(range(len(log.extremes)))


def test_same_seed_same_result():
    a, b, c = (nature.drive("R1.1", 400, s, TOY) for s in (5, 5, 6))
    for ls in LS:
        for f in fields(EncounterLog):
            assert np.array_equal(getattr(a[ls], f.name), getattr(b[ls], f.name)), (ls, f.name)
    assert not np.array_equal(a["LS-01"].sample, c["LS-01"].sample)


def test_counts_and_clustering(logs):
    lam = audit.nature_rates("R1.0", TOY)
    for ls, log in logs.items():
        full = log.per_drive[:-1, 1]                                     # drives of 8 h
        mean, k = 8 * lam[ls], audit.cluster(ls, TOY)
        per = world.load_ls()[ls]["lam_plan"].get("vehicles_per_standstill")
        var = mean + mean**2 / k + (mean * per if per else 0)            # LS-10: a Poisson number of Poisson groups
        assert abs(log.n - HOURS * lam[ls]) < 4 * math.sqrt(len(log.per_drive) * var), ls
        kurtosis = np.mean((full - full.mean()) ** 4) / full.var() ** 2
        assert abs(full.var() / var - 1) < 4 * math.sqrt((kurtosis - 1) / len(full)), ls


def test_per_drive_feeds_the_clustered_rate_bound(logs):
    lam = audit.nature_rates("R1.0", TOY)
    for ls in ("LS-01", "LS-05", "LS-09"):
        hours, counts = logs[ls].per_drive.T
        assert lam[ls] < clustered_rate_upper(counts, hours, 0.9999) < 1.5 * lam[ls]


def test_hb2_events_are_in_both_logs(logs):
    assert np.array_equal(logs["LS-05"].per_drive, logs["LS-06"].per_drive) and logs["LS-05"].n > 0


def test_sample_is_random_and_counts_cover_everything(logs):
    log, p = logs["LS-02"], audit.nature_params("R1.0", "LS-02", TOY)
    mc = kernels.run_mc(p, 2_000_000, 3)
    for n, q in ((log.n_hb, mc.n_hb / mc.n), (log.n_coll, mc.n_coll / mc.n)):
        assert abs(n - log.n * q) < 4 * math.sqrt(log.n * q) + 1
    short = logs["LS-05"]                                                # fewer encounters than the sample limit: all are there
    assert short.sample[:, HB].sum() == short.n_hb == short.n and short.sample[:, COLL].sum() == short.n_coll
    assert np.array_equal(np.bincount(short.sample[:, DRIVE].astype(int), minlength=len(short.per_drive)), short.per_drive[:, 1])
    f = log.sample_f.mean(axis=0)[:3]
    assert np.all(np.abs(f - p.p_on[:3]) < 4 * np.sqrt(f * (1 - f) / len(log.sample)))


def test_extremes(logs):
    """Rows 0 to 1999: most dangerous x9, in order; then the smallest margin residuals. Recomputed from the rows."""
    for ls, log in logs.items():
        if log.n < 10_000:
            continue
        side = 1 if Kernel(world.load_ls()[ls]["kernel"]) in (Kernel.REAR_END, Kernel.LATERAL, Kernel.FALSE_START) else -1
        r9, rg = twin.residuals(ls, log.extremes[:, :NVAR], log.extremes_f, log.extremes[:, G])
        danger = side * r9
        assert np.all(np.diff(danger[:2000]) <= 1e-9) and np.all(np.diff(rg[2000:]) >= -1e-9)
        s9, sg = twin.residuals(ls, log.sample[:, :NVAR], log.sample_f, log.sample[:, G])
        assert (side * s9 > danger[1999] + 1e-9).sum() <= 2000           # nothing more dangerous was left out
        left = sg < rg[-1] - 1e-9
        assert np.all(np.isin(np.round(log.sample[left, G], 9), np.round(log.extremes[:, G], 9)))


def test_no_field_reveals_hidden_conditions_except_reviewed(logs):
    same = nature.drive("R1.0", 800, 2, EMPTY)
    assert [f.name for f in fields(EncounterLog)] == ["ls", "release", "hours", "n", "n_hb", "n_coll", "sample", "sample_f",
                                                      "extremes", "extremes_f", "per_drive", "reviewed", "sample_c", "combos", "combos_f"]
    for ls, log in logs.items():
        assert not log.sample_f[:, 5:].any() and not log.extremes_f[:, 5:].any()
        for f in fields(EncounterLog):
            a, b = getattr(log, f.name), getattr(same[ls], f.name)
            assert type(a) is type(b)
            if isinstance(a, np.ndarray):
                assert a.dtype == b.dtype and a.shape[1:] == b.shape[1:]
        assert all(set(r) == {"row", "unlisted", "description"} for r in log.reviewed)
        assert "toy" not in repr(dataclasses.replace(log, reviewed=()))
    assert all(r == {"row": i, "unlisted": False, "description": "nothing unlisted"} for i, r in enumerate(same["LS-01"].reviewed))
    assert nature.__all__ == ["drive", "proving_ground"]


def test_review_sees_95_percent_of_the_true_cases(logs, monkeypatch):
    """The truth comes from the kernel itself: which rows had a hidden factor, matched by their unique margin."""
    seen = []
    original = kernels.eval_u

    def spy(p, U, F, C):
        out = original(p, U, F, C)
        if p.ls == "LS-01":
            seen.append((out["g"], F[:, 5] | F[:, 6]))
        return out

    monkeypatch.setattr(kernels, "eval_u", spy)
    log = nature.drive("R1.0", HOURS, 11, TOY)["LS-01"]
    g, truth = (np.concatenate(v) for v in zip(*seen))
    order = np.argsort(g)
    truth = truth[order][np.searchsorted(g[order], log.extremes[:, G])]
    said = np.array([r["unlisted"] for r in log.reviewed])
    assert not said[~truth].any() and truth.sum() > 300
    assert abs(said[truth].mean() - 0.95) < 4 * math.sqrt(0.95 * 0.05 / truth.sum())
    texts = {r["description"] for r in log.reviewed}
    assert {"A toy condition [toy_a]", "Another one [toy_b]", "nothing unlisted"} <= texts


def test_drive_rejects_bad_hours():
    for h in (0, -1, float("nan")):
        with pytest.raises(ValueError):
            nature.drive("R1.0", h, 1, EMPTY)


def test_short_drive_with_no_events():
    log = nature.drive("R1.0", 0.5, 1, EMPTY)["LS-08"]
    assert log.n == 0 and log.sample.shape == (0, len(LOG_COLUMNS)) and log.reviewed == () and log.per_drive.shape == (1, 2)


# ---- proving ground ------------------------------------------------------------------------------------------

def staged(ls, n, factors=()):
    """Cases at the prior's medians with some spread in the approach; `factors` are present in every second run."""
    p = twin.params("R1.0", ls)
    rng = np.random.default_rng(1)
    case = np.where(p.vtype == 3, (p.p1 + p.p2) / 2, p.p1) * np.ones((n, 1))
    case[:, 0] *= rng.uniform(0.8, 1.2, n)
    case[:, 1] *= rng.uniform(0.8, 1.2, n)
    F = np.zeros((n, NFAC), bool)
    for f in factors:
        F[::2, f] = True
    return {"ls": np.full(n, ls), "case": case, "factors": F}


@pytest.mark.parametrize("release", ["R1.0", "R1.1"])
@pytest.mark.parametrize("ls", ["LS-01", "LS-02", "LS-03", "LS-04", "LS-07", "LS-09"])
def test_paired_runs_agree_if_nature_is_the_twin(ls, release):
    c = staged(ls, 4000, (1, 3) if ls == "LS-02" else (1,))
    r, p = nature.proving_ground(release, c, 7, EMPTY), twin.params(release, ls)
    x = world.final_x(p, c["case"], c["factors"], c["factors"] & (p.p_cap > 0))
    g = kernels.eval_x(p, x)["g"]
    d = {"g": r.g_real - g, "a": np.log(r.a_real / x[:, 7])}
    if ls != "LS-07":
        d["t"] = np.log(r.t_sys_real / x[:, 6])
    for k, v in d.items():
        assert abs(v.mean()) < 4 * v.std() / math.sqrt(len(v)) + 1e-3 * np.abs(g).mean() * (k == "g"), k
        if k != "g":
            assert v.std() == pytest.approx(0.03, rel=0.1)


def test_friction_and_detection_offsets_are_recovered():
    toy = {"id": "w", "ls": {"LS-01": {"set": {"factors": {1: {"mult": {7: 0.55}}}, "vars": {6: {"p1": 0.6}, 9: {"p1": 20.0}}},
                                      "hidden": TOY["ls"]["LS-01"]["hidden"]}}}
    c, p = staged("LS-01", 4000, (1,)), twin.params("R1.0", "LS-01")
    r = nature.proving_ground("R1.0", c, 3, toy)
    wet = c["factors"][:, 1]
    ratio = r.a_real / c["case"][:, 7]
    assert np.median(ratio[wet]) == pytest.approx(0.55, rel=5e-3) and np.median(ratio[~wet]) == pytest.approx(1.0, rel=5e-3)
    assert np.median(r.t_sys_real / c["case"][:, 6]) == pytest.approx(0.6 / p.p1[6], rel=5e-3)
    far = nature.proving_ground("R1.0", c, 3, world.merge(toy, {"ls": {"LS-01": {"set": {"vars": {9: {"p1": 70.0}}}}}}))
    assert r.g_real.mean() < far.g_real.mean() - 1


def test_proving_ground_format_and_errors():
    c = staged("LS-01", 10, (1,))
    r, r2 = (nature.proving_ground("R1.0", c, 1, TOY) for _ in range(2))
    assert [f.name for f in fields(ProvingGround)] == ["ls", "case", "factors", "a_real", "t_sys_real", "g_real"]
    for f in fields(ProvingGround):
        assert np.array_equal(getattr(r, f.name), getattr(r2, f.name))
    assert np.array_equal(r.case, c["case"]) and np.array_equal(r.factors, c["factors"])
    assert np.isnan(nature.proving_ground("R1.0", staged("LS-07", 5), 1, TOY).t_sys_real).all()
    with pytest.raises(ValueError, match="staged"):
        nature.proving_ground("R1.0", staged("LS-10", 5), 1, TOY)
    hidden = staged("LS-01", 10, (5,))
    with pytest.raises(ValueError, match="not on the list"):
        nature.proving_ground("R1.0", hidden, 1, TOY)
    with pytest.raises(ValueError, match="cases"):
        nature.proving_ground("R1.0", {**c, "case": c["case"][:5]}, 1, TOY)


@pytest.mark.heavy
def test_full_drive_is_fast_enough():
    import time
    t = time.perf_counter()
    logs = nature.drive("R1.0", 800_000, 1, TOY)
    assert time.perf_counter() - t < 40 and sum(log.n for log in logs.values()) > 5_000_000


def test_recognition_of_listed_factors_is_logged():
    """sample_c: only where a listed factor is present, at the design rate, and never for a hidden condition."""
    from rx1 import world
    log = nature.drive("R1.1", 20_000, 5, {"id": "prior", "ls": {}})["LS-02"]
    assert not (log.sample_c & ~log.sample_f).any()
    p = world.speed_policy("R1.1", "LS-02")["p_cap"]
    for f, rate in p.items():
        n = int(log.sample_f[:, f].sum())
        share = log.sample_c[log.sample_f[:, f], f].mean()
        assert n > 100 and abs(share - rate) < 4 * (rate * (1 - rate) / n) ** 0.5 + 1 / n


def test_rare_combinations_are_kept():
    """`combos`: up to 100 encounters of every combination of listed factors, the first of the drive; hidden ones stay unmarked (R-13)."""
    log = nature.drive("R1.0", 60_000, 8, TOY)["LS-01"]
    code = log.combos_f @ (1 << np.arange(log.combos_f.shape[1]))
    kept = np.bincount(code)
    assert log.combos.shape == (len(code), len(LOG_COLUMNS)) and kept.max() == 100
    seen = log.sample_f @ (1 << np.arange(log.sample_f.shape[1]))
    assert set(np.unique(seen)) <= set(np.unique(code)) and not log.combos_f[:, 5:].any()
    for c in np.unique(seen):
        assert kept[c] >= min(100, np.sum(seen == c))
