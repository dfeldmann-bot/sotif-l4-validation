"""Tests of the knowledge base: consistency, search, and the arithmetic behind corrections.yaml."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import chi2, nct

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import check_sources  # noqa: E402
import kb  # noqa: E402

QUESTIONS = [
    ("How is the Good-Turing missing mass bounded with confidence?", "routes.yaml|corrections.yaml|07-scenario"),
    ("Is subset simulation biased conservative?", "corrections.yaml|contradictions.yaml"),
    ("conservative Bayesian versus zero-failure miles", "contradictions.yaml|routes.yaml"),
    ("pedestrian fatality injury curve Rosen Lubbe", "contradictions.yaml|sources.yaml"),
    ("What does EU 2022/1426 say about fatalities per hour?", "contradictions.yaml|sources.yaml|edges.tsv"),
    ("StVG technical supervision releases manoeuvres", "contradictions.yaml|edges.tsv"),
    ("triggering conditions 2x2 interaction contrast", "routes.yaml|SPEC.md"),
    ("Annex C.2 critique one triple per harm Putze", "contradictions.yaml|12-literature|routes.yaml|sources.yaml"),
    ("importance sampling effective sample size dimension", "corrections.yaml|11-feasibility"),
    ("Gaussian copula dependence between scenario parameters", "03-gaussian|routes.yaml"),
    ("kernel K1 crossing occlusion visible distance", "SPEC.md"),
    ("How is a hidden triggering condition detected by the field fleet?", "SPEC.md|PLAN.md"),
]


def test_sources_consistent():
    problems, counts = check_sources.check(HERE)
    assert problems == []
    assert sum(counts.values()) > 0


def test_check_finds_missing_source(tmp_path):
    for p in HERE.iterdir():
        if p.is_file():
            (tmp_path / p.name).write_bytes(p.read_bytes())
    with open(tmp_path / "edges.tsv", "a", encoding="utf-8") as fh:
        fh.write("a\tb\tc\td\tnobody2000\n")
    problems, _ = check_sources.check(tmp_path)
    assert any("nobody2000" in p for p in problems)


@pytest.mark.parametrize("question,wanted", QUESTIONS)
def test_search(question, wanted):
    top = [file for file, _, _ in kb.ask(question, 3)]
    assert any(w in file for file in top for w in wanted.split("|")), top


def test_cor1_missing_mass_terms():
    n, delta = 200_000, 0.05
    assert math.sqrt(math.log(1 / delta) / n) == pytest.approx(3.9e-3, rel=0.01)
    assert (1 + math.sqrt(2)) * math.sqrt(math.log(2 / delta) / n) == pytest.approx(1.04e-2, rel=0.01)


@pytest.mark.parametrize("d", [2, 50])
def test_cor2_ess_depends_on_shift_length_only(d, seed=1):
    x = np.random.default_rng(seed).standard_normal((200_000, d))
    mu = np.full(d, 1 / math.sqrt(d))                  # shift of length 1
    w = np.exp(-(x + mu) @ mu + 0.5 * mu @ mu)         # N(0, I) / N(mu, I) at proposal samples
    assert w.sum() ** 2 / (w @ w) / len(w) == pytest.approx(math.exp(-1), rel=0.05)


def _subset_estimate(rng, n=1000, p0=0.1):
    """Subset simulation on the score x1; failure if x1 > 4 or x2 > 4.2 (component-wise Metropolis)."""
    x, p = rng.standard_normal((n, 2)), 1.0
    for _ in range(12):
        fail = (x[:, 0] > 4) | (x[:, 1] > 4.2)
        level = np.quantile(x[:, 0], 1 - p0)
        if level >= 4 or fail.mean() >= p0:
            return p * fail.mean()
        chains = x[x[:, 0] > level]
        p *= len(chains) / n
        out = [chains]
        for _ in range(n // len(chains) - 1):
            cand = chains + rng.uniform(-1, 1, chains.shape)
            keep = rng.random(chains.shape) < np.exp(0.5 * (chains ** 2 - cand ** 2))
            new = np.where(keep, cand, chains)
            chains = np.where((new[:, 0] > level)[:, None], new, chains)
            out.append(chains)
        x = np.concatenate(out)
    return 0.0


def test_cor3_subset_simulation_can_be_low(seed=2):
    rng = np.random.default_rng(seed)
    truth = sum(0.5 * math.erfc(t / math.sqrt(2)) for t in (4.0, 4.2))
    assert np.median([_subset_estimate(rng) for _ in range(100)]) < 0.85 * truth


def test_cor4_zero_failures_under_importance_sampling(seed=3):
    """Proposal a N(0,1) + (1-a) N(3,1); the true failure region x < -3 is not the expected one."""
    rng = np.random.default_rng(seed)
    a, n, level, p_true = 0.1, 1000, math.log(20), 0.5 * math.erfc(3 / math.sqrt(2))
    claimed, valid = level * 0.1 / n, level / (a * n)   # w_k = 0.1 from a pilot; 1/a guaranteed
    zero = 0
    for _ in range(2000):
        x = rng.standard_normal(n) + np.where(rng.random(n) < a, 0.0, 3.0)
        zero += not (x < -3).any()
    assert zero / 2000 > 0.5 and claimed < p_true < valid and valid > level / n


@pytest.mark.parametrize("z,old_coverage", [(0.5, 0.72), (1.0, 0.84), (3.0, 0.93)])
def test_cor5_margin_needs_noncentral_t(z, old_coverage, seed=4):
    """Coverage of mu + z sigma by the two margin rules (mu = 0, sigma = 1, m = 240, nominal 0.95)."""
    rng = np.random.default_rng(seed)
    m, conf, runs = 240, 0.95, 400_000
    mean = rng.standard_normal(runs) / math.sqrt(m)
    sd = np.sqrt(rng.chisquare(m - 1, runs) / (m - 1))
    old = mean + z * sd * math.sqrt((m - 1) / chi2.ppf(1 - conf, m - 1))
    new = mean + sd * nct.ppf(conf, m - 1, z * math.sqrt(m)) / math.sqrt(m)
    assert np.mean(old >= z) == pytest.approx(old_coverage, abs=0.005)
    assert np.mean(new >= z) == pytest.approx(conf, abs=0.002)
