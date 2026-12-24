"""True risk of the fictional RX-1. For the audit only: no process code may import this module or see its results.

truth   harm probabilities of nature per encounter or HB event, with standard errors, and the rates
risk    sums per acceptance criterion, 1/h
split   where the harm of one scenario comes from (factor combinations, hidden factors)
worlds, scale_to   random worlds of the same family for the metrics M5, M6 and M8

Method, and why it has no bias
  q = sum over s of P(s) E[h(U, s)], with s = (factors F, effective speed cap) and U the standard normals.
  1. P(s) is exact: the factor network and the recognition events are enumerated. Only the lowest cap that is recognised
     acts, so recognition enters as the cap level, not as 2^n events.
  2. Per stratum the normals 0 to 8 come from a proposal: with probability NOMINAL the original density, else a product of
     densities that are constant multiples of the normal density on cells of width 0.5. A draw u has the weight
     f(u) / proposal(u), which is at most 1 / NOMINAL, also in regions that no pilot run has seen.
  3. Every point of a scrambled Sobol set is uniform on the unit cube, so the weighted mean of a scramble is unbiased for
     any fixed proposal. The points of variable 9 are a trapezoid rule with a random offset per row (kernels.line_integral).
  4. Strata that matter little are drawn together: s with its exact conditional probability, weight at most P(rest) / NOMINAL.
  5. Proposals, choice of strata and numbers of rows come from pilot runs with their own random numbers. The pilot results
     do not enter the estimate, and nothing is repeated or stopped after a look at the final result.
  The standard error is the spread over SCRAMBLES independent scrambles.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
from dataclasses import fields, replace

import numpy as np
from scipy.special import ndtr, ndtri
from scipy.stats import qmc

from rx1 import kernels, twin, world as definitions
from rx1.audit import nature_params as _nature
from rx1.contracts import LINE, NFAC, NVAR, Kernel, LSParams, VType

CACHE = pathlib.Path(__file__).resolve().with_name("world") / "truth.json"
OUTPUTS = ("hb", "coll", "serious", "fatal")
SCRAMBLES = 16
NOMINAL = 0.15                                  # share of the original density in the proposal
EDGES = np.r_[-np.inf, np.arange(-5.0, 5.01, 0.5), np.inf]
P_CELL = np.where(EDGES[1:] <= 0, ndtr(EDGES[1:]) - ndtr(EDGES[:-1]), ndtr(-EDGES[:-1]) - ndtr(-EDGES[1:]))
# K1: cells of t_arr minus its reference time (_reference), s
MEET = np.r_[-6.0, -4.0, -3.0, np.arange(-2.0, 4.01, 0.25), 5.0, 6.0, 8.0, 10.0, 13.0, 16.0]
LATE = np.r_[-6.0, -3.0, -1.0, -0.3, 0.0, 0.01, 0.02, 0.035, 0.05, 0.07, 0.1, 0.15, 0.2, 0.3, 0.4, 0.55, 0.7, 0.9, 1.2, 1.6, 2.5, 4.0, 8.0, 16.0]
GRID, PILOT_GRID = 201, 101                     # nodes of the line integral; the random offset removes the bias of a coarse grid
PILOT_ROWS, PILOT_ROUNDS = 1024, 4              # per stratum
MIN_ROWS = 64                                   # per stratum and scramble
PILOT_MIX = np.array([0.02, 0.1, 1.0, 0.3])      # weight of hb, coll, serious, fatal in the adaptation
WANTED = {"hb": 0.02, "coll": 0.02, "serious": 0.01, "fatal": 0.02}   # relative standard error the number of rows is planned for
MAX_ROWS = 2**18                                # per scramble


# ---- strata ------------------------------------------------------------------------------------------------

def strata(p: LSParams) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(P [S], F [S, NFAC], C [S, NFAC]): all factor combinations times the cap level; P sums to 1."""
    combos = [(1.0, np.zeros(NFAC, bool))]
    for f in range(NFAC):
        out = []
        for w, F in combos:
            q = p.p_on[f] if p.parent[f] < 0 or F[p.parent[f]] else p.p_off[f]
            on = F.copy()
            on[f] = True
            out += [(w * (1 - q), F), (w * q, on)]
        combos = [c for c in out if c[0] > 0]
    P, Fs, Cs = [], [], []
    for w, F in combos:
        rest = w
        acting = [f for f in np.argsort(p.cap_f, kind="stable") if F[f] and p.p_cap[f] > 0 and p.cap_f[f] < p.hi[0]]
        for f in acting:                        # the lowest recognised cap is that of f
            P.append(rest * p.p_cap[f])
            Fs.append(F)
            Cs.append(np.arange(NFAC) == f)
            rest *= 1 - p.p_cap[f]
        P.append(rest)
        Fs.append(F)
        Cs.append(np.zeros(NFAC, bool))
    P = np.array(P)
    keep = P > 0
    return P[keep], np.array(Fs)[keep], np.array(Cs)[keep]


# ---- draws -------------------------------------------------------------------------------------------------

def _sobol(n: int, d: int, rng: np.random.Generator) -> np.ndarray:
    """n = 2^k scrambled Sobol points in the open unit cube."""
    v = qmc.Sobol(d, scramble=True, bits=52, rng=rng).random_base2(int(np.log2(n)))
    return np.clip(v, 2.0**-53, 1 - 2.0**-53)


def _follows_ego(p: LSParams) -> bool:
    """K1: harm needs both road users in the zone at about the same time, so t_arr is drawn relative to s0 / v0."""
    free = np.array_equal(p.chol[2], np.eye(NVAR)[2]) and not p.chol[3:, 2].any()
    return p.kernel == Kernel.CROSSING and p.vtype[2] == VType.LOGNORMAL and free


def _final(p: LSParams, i: int, U, F) -> np.ndarray:
    """Variable i < 9 of each row after multipliers and clip, before the caps."""
    z = U[:, :i + 1] @ p.chol[i, :i + 1]
    t = VType(p.vtype[i])
    x = (np.full(len(z), p.p1[i]) if t == VType.CONST else p.p1[i] + p.p2[i] * z if t == VType.NORMAL else
         p.p1[i] * np.exp(p.p2[i] * z) if t == VType.LOGNORMAL else p.p1[i] + (p.p2[i] - p.p1[i]) * ndtr(z))
    return np.clip(x * np.where(F, p.mult[:, i], 1.0).prod(1), p.lo[i], p.hi[i])


def _references(p: LSParams, U, F, C) -> tuple[np.ndarray, np.ndarray]:
    """Two times that t_arr is compared with: RX-1 would reach the zone without braking (MEET); and the partner comes into view
    at the last moment at which RX-1 can still stop in front of the zone (LATE)."""
    v0 = np.minimum(np.minimum(_final(p, 0, U, F), p.cap), np.where(F & C, p.cap_f, np.inf).min(1))
    meet = _final(p, 1, U, F) / v0
    return meet, meet + _final(p, 5, U, F) / _final(p, 3, U, F) - _final(p, 6, U, F) - v0 / (2 * _final(p, 7, U, F))


def _cell(mass, r) -> tuple[np.ndarray, np.ndarray]:
    """Cell of each uniform r for the given masses, and the position inside the cell in [0, 1]."""
    cum = np.r_[0.0, np.cumsum(mass)]
    cum[-1] = 1.0
    cell = np.clip(np.searchsorted(cum, r, side="right") - 1, 0, len(mass) - 1)
    return cell, np.clip((r - cum[cell]) / mass[cell], 0.0, 1.0)


def _draw(p: LSParams, m: dict, v: np.ndarray, F, C) -> tuple[np.ndarray, np.ndarray, dict]:
    """Normals [n, NVAR], weights f / proposal, and per variable the pairs (cell, share) that produced the density.

    m {variable: cell masses of the product part}; v [n, len(m) + 1]: uniforms, the last one chooses between product and
    original density; F, C [n, NFAC]. For t_arr in K1 the cells of MEET and LATE stand one after the other in m[2]; its
    density is the sum of both parts."""
    U, ratio, used = np.zeros((len(v), NVAR)), np.ones(len(v)), {}
    original = v[:, -1] < NOMINAL
    follows = _follows_ego(p)
    for k, i in enumerate(sorted(m, key=lambda i: (i == 2, i))):      # t_arr last: its references need the others
        r = v[:, k]
        cell, part = _cell(m[i], r)
        if i == 2 and follows:
            lo, hi = np.r_[MEET[:-1], LATE[:-1]], np.r_[MEET[1:], LATE[1:]]
            first, refs = len(MEET) - 1, _references(p, U, F, C)
            scale = p.p1[i] * np.where(F, p.mult[:, i], 1.0).prod(1)
            t = np.where(cell < first, *refs) + lo[cell] + part * (hi - lo)[cell]
            u = np.where(original, ndtri(r), np.log(np.maximum(t, 1e-300) / scale) / p.p2[i])
            impossible = ~original & (np.abs(u) > 9.0)                # t <= 0 or beyond the grid of the normals: weight 0
            u = np.clip(u, -9.0, 9.0)
            t = scale * np.exp(p.p2[i] * u)
            pairs = []
            for edges, ref, start in ((MEET, refs[0], 0), (LATE, refs[1], first)):
                j = np.searchsorted(edges, t - ref, side="right") - 1
                inside = (j >= 0) & (j < len(edges) - 1)
                j = np.clip(j, 0, len(edges) - 2)
                pairs.append((start + j, np.where(inside, m[i][start + j] / (edges[j + 1] - edges[j]), 0.0)))
            density = pairs[0][1] + pairs[1][1]                       # per second; dt/du = p2 t
            ratio *= density * p.p2[i] * t * np.sqrt(2 * np.pi) * np.exp(0.5 * u * u)
            ratio[impossible] = np.inf
            used[i] = [(j, d / np.maximum(density, 1e-300)) for j, d in pairs]
        else:
            lo, hi = EDGES[cell], EDGES[cell + 1]
            # inverse distribution function inside the cell, from the nearer tail
            u = np.where(hi <= 0, ndtri(ndtr(lo) + part * P_CELL[cell]), -ndtri(ndtr(-hi) + (1 - part) * P_CELL[cell]))
            u = np.clip(np.where(original, ndtri(r), u), -9.0, 9.0)
            cell = np.clip(np.searchsorted(EDGES, u, side="right") - 1, 0, len(P_CELL) - 1)
            ratio *= m[i][cell] / P_CELL[cell]
            used[i] = [(cell, np.ones(len(u)))]
        U[:, i] = u
    return U, 1.0 / (NOMINAL + (1 - NOMINAL) * ratio), used


def _integrate(p: LSParams, U, F, C, offset, grid: int) -> np.ndarray:
    """[n, 4] line integrals in the order of OUTPUTS."""
    o = kernels.line_integral(p, U, F, C, grid=grid, offset=offset)
    return np.column_stack([o["hb"], o["coll"], o["p_serious"], o["p_fatal"]])


# ---- pilot -------------------------------------------------------------------------------------------------

def _pilot(p: LSParams, P, F, C, rng) -> tuple[dict, np.ndarray, np.ndarray]:
    """Cell masses {variable: [S, cells]} adapted to the harm; mean and spread [S, 4] of the weighted outputs."""
    S, start = len(P), {}
    for i in range(LINE):
        if p.vtype[i] != VType.CONST:
            start[i] = (np.r_[np.diff(MEET) ** 0.5, np.diff(LATE) ** 0.5] if i == 2 and _follows_ego(p) else np.diff(ndtr(EDGES / 1.7)))
            start[i] = start[i] / start[i].sum()
    m = {i: np.tile(a, (S, 1)) for i, a in start.items()}
    s = np.repeat(np.arange(S), PILOT_ROWS)
    for _ in range(PILOT_ROUNDS):
        draws = [_draw(p, {i: a[k] for i, a in m.items()}, _sobol(PILOT_ROWS, len(m) + 1, rng), np.tile(F[k], (PILOT_ROWS, 1)),
                       np.tile(C[k], (PILOT_ROWS, 1))) for k in range(S)]
        U, w = np.concatenate([d[0] for d in draws]), np.concatenate([d[1] for d in draws])
        H = _integrate(p, U, F[s], C[s], rng.random(len(U)), PILOT_GRID) * w[:, None]
        mean, sd = H.reshape(S, PILOT_ROWS, 4).mean(1), H.reshape(S, PILOT_ROWS, 4).std(1)
        size = (H / np.maximum(P @ mean, 1e-300)) ** 2 @ PILOT_MIX
        for i, old in m.items():
            hit = np.zeros(old.shape)
            for part in range(len(draws[0][2][i])):
                cell, share = (np.concatenate([d[2][i][part][j] for d in draws]) for j in (0, 1))
                np.add.at(hit, (s, cell), size * share)
            # the best product density has cell masses proportional to the root of (old mass x mean square of the outputs)
            g = np.sqrt(old * hit)
            g = 0.5 * g + 0.25 * np.pad(g, ((0, 0), (1, 0)))[:, :-1] + 0.25 * np.pad(g, ((0, 0), (0, 1)))[:, 1:]
            pooled = P @ g
            if pooled.sum() == 0:
                continue
            own = g.sum(1, keepdims=True)
            g = np.where(own > 0, 0.9 * g / np.maximum(own, 1e-300), 0.0) + np.where(own > 0, 0.1, 1.0) * pooled / pooled.sum()
            m[i] = 0.93 * g + 0.07 * start[i]
    return m, mean, sd


def _plan(P, mean, sd, rows: int | None) -> tuple[np.ndarray, int]:
    """Rows per scramble and stratum (0 = drawn with the rest) and rows of the rest, all powers of two."""
    total = np.maximum(P @ mean, 1e-300)
    spread = P[:, None] * sd / total / np.array([WANTED[k] for k in OUTPUTS])     # in units of the wanted error
    size = np.sqrt((spread**2).max(1))
    n = rows if rows is not None else min(MAX_ROWS, 2.0 * size.sum() ** 2 / SCRAMBLES)     # 2 = reserve for a poor pilot
    share = (P[:, None] * mean / total).max(1)
    order = np.argsort(share)
    small = np.zeros(len(P), bool)
    small[order[np.cumsum(share[order]) < 0.01]] = True
    each = np.where(small, 0, np.maximum(n * size / max(size.sum(), 1e-300), MIN_ROWS))
    each = np.where(each > 0, 2 ** np.ceil(np.log2(np.maximum(each, 1))), 0).astype(int)
    return each, int(2 ** np.ceil(np.log2(max(n / 16, 1024)))) if small.any() else 0


# ---- estimate of one block ---------------------------------------------------------------------------------

def estimate(p: LSParams, seed: int = 0, rows: int | None = None, grid: int = GRID, detail: bool = False) -> dict:
    """q_* and se_* of one block; rows = planned rows per scramble (default: from the wanted accuracy).

    detail=True adds 'combos': per stratum the factors, the cap index, the probability and the contributions to q."""
    P, F, C = strata(p)
    root = np.random.SeedSequence([seed, int(p.ls[3:]), int(digest(p)[:8], 16)])
    pilot_seed, *seeds = root.spawn(1 + SCRAMBLES)
    m, mean, sd = _pilot(p, P, F, C, np.random.default_rng(pilot_seed))
    each, n_rest = _plan(P, mean, sd, rows)
    rest, dims = np.flatnonzero(each == 0), len(m) + 1
    cum = np.cumsum(P[rest])
    pooled = {i: np.average(a[rest], axis=0, weights=P[rest] * (mean[rest, 2] + 1e-300)) for i, a in m.items()} if len(rest) else {}
    per_scramble = []
    for s in seeds:
        rng = np.random.default_rng(s)
        U, w, label = [], [], []
        for k in np.flatnonzero(each):
            row = np.full(each[k], k)
            u, wk, _ = _draw(p, {i: a[k] for i, a in m.items()}, _sobol(each[k], dims, rng), F[row], C[row])
            U.append(u)
            w.append(wk * P[k] / each[k])
            label.append(row)
        if len(rest):
            v = _sobol(n_rest, dims + 1, rng)
            row = rest[np.minimum(np.searchsorted(cum / cum[-1], v[:, -1], side="right"), len(rest) - 1)]
            u, wk, _ = _draw(p, pooled, v[:, :-1], F[row], C[row])
            U.append(u)
            w.append(wk * cum[-1] / n_rest)
            label.append(row)
        U, w, label = np.concatenate(U), np.concatenate(w), np.concatenate(label)
        H = _integrate(p, U, F[label], C[label], rng.random(len(U)), grid) * w[:, None]
        part = np.zeros((len(P), 4))
        np.add.at(part, label, H)
        per_scramble.append(part)
    T = np.array(per_scramble)                                      # [SCRAMBLES, S, 4]
    q, se = T.sum(1).mean(0), T.sum(1).std(0, ddof=1) / np.sqrt(SCRAMBLES)
    out = {f"q_{k}": float(q[i]) for i, k in enumerate(OUTPUTS)} | {f"se_{k}": float(se[i]) for i, k in enumerate(OUTPUTS)}
    if p.hb_event:                                                  # the scenario counts the events: true by definition
        out["q_hb"], out["se_hb"] = 1.0, 0.0
    out["rows"] = int(SCRAMBLES * (each.sum() + (n_rest if len(rest) else 0)))
    if detail:
        out["scrambles"] = T.sum(1)
        out["combos"] = [dict(factors=[p.factor_names[f] for f in np.flatnonzero(F[k])], index=np.flatnonzero(F[k]).tolist(),
                              cap=(int(np.flatnonzero(C[k])[0]) if C[k].any() else None), prob=float(P[k]),
                              **{f"q_{o}": float(T[:, k, i].mean()) for i, o in enumerate(OUTPUTS)}) for k in range(len(P))]
    return out


# ---- cache and public functions ----------------------------------------------------------------------------

def _sha(path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def digest(p: LSParams) -> str:
    """sha256 of every number of a block that the kernel uses, and of the kernel source. Names do not count."""
    h = hashlib.sha256(_sha(kernels._SRC).encode())
    for f in fields(p):
        if f.name not in ("ls", "harm_group", "factor_names", "hidden"):
            v = getattr(p, f.name)
            h.update(f.name.encode() + b"=" + (b"None" if v is None else np.asarray(v, float).tobytes()))
    return h.hexdigest()


def _settings() -> str:
    """Hash of this file without the documentation would be fragile, so the numbers that change a result are named."""
    return repr((SCRAMBLES, NOMINAL, EDGES.tolist(), GRID, PILOT_GRID, PILOT_ROWS, PILOT_ROUNDS, MIN_ROWS, WANTED, MAX_ROWS))


def _key(p: LSParams) -> str:
    return hashlib.sha256((p.ls + digest(p) + _settings()).encode()).hexdigest()


def _read_cache() -> dict:
    return json.loads(CACHE.read_text(encoding="utf-8"))["cells"] if CACHE.exists() else {}


_memory: dict = {}


def _cached(p: LSParams, rows, seed) -> dict:
    """Estimate of one block; from truth.json if an entry has the hash of exactly this block, kernel and settings."""
    if rows is None and seed == 0:
        key = _key(p)
        hit = _read_cache().get(key)
        if hit is not None:
            return {k: v for k, v in hit.items() if k[:2] in ("q_", "se")}
        if key not in _memory:
            _memory[key] = estimate(p)
        return {k: v for k, v in _memory[key].items() if k[:2] in ("q_", "se")}
    return {k: v for k, v in estimate(p, seed, rows).items() if k[:2] in ("q_", "se")}


def block(release: str, ls: str, hidden: bool = True, world=None) -> LSParams:
    """Nature's block. hidden=False switches off the conditions that the findings of the release do not list."""
    p = _nature.nature_params(release, ls, world)
    return p if hidden else p.without_hidden()


def truth(release: str, hidden: bool = True, world=None, rows: int | None = None, seed: int = 0) -> dict[str, dict]:
    """{LS: q_hb, q_coll, q_serious, q_fatal per encounter or HB event, se_* of each, lam in 1/h}.

    world as in nature_params.load_world; rows = rows per scramble, a smaller number is faster and less exact."""
    lam = _nature.nature_rates(release, world)
    return {ls: {**_cached(block(release, ls, hidden, world), rows, seed), "lam": lam[ls]} for ls in lam}


def criteria() -> dict[str, dict]:
    """{AC id: harm_group, tier, limit in 1/h, ...} from the work products."""
    return definitions.read_yaml(definitions.WORKPRODUCTS / "cl06_hazards.yaml")["acceptance_criteria"]


def total(table: dict[str, dict]) -> dict[str, float]:
    """Risk per acceptance criterion in 1/h from a table of `truth`."""
    group = {ls: d["harm_group"] for ls, d in definitions.load_ls().items()}
    return {ac: sum(t["lam"] * t[f"q_{a['tier']}"] for ls, t in table.items() if group[ls] == a["harm_group"])
            for ac, a in criteria().items()}


def risk(release: str, hidden: bool = True, world=None, rows: int | None = None, seed: int = 0) -> dict[str, float]:
    """True risk per acceptance criterion, events per hour of one vehicle."""
    return total(truth(release, hidden, world, rows, seed))


def split(release: str, ls: str, world=None, seed: int = 0) -> dict:
    """Where the harm of one scenario comes from.

    combos: contributions to q per factor combination and cap level, largest first.
    hidden: {key: {rate: encounters per hour with the condition, q_*: harm per encounter with it (all other factors as they
    come), share_*: (q - q with this condition switched off) / q}}."""
    p = block(release, ls, True, world)
    lam = _nature.nature_rates(release, world)[ls]
    whole = estimate(p, seed, detail=True)
    out = {"combos": sorted(whole["combos"], key=lambda c: -c["q_serious"]), "hidden": {}}
    for f in p.hidden:
        off, on = p.p_on.copy(), p.p_on.copy()
        off_, on_ = p.p_off.copy(), p.p_off.copy()
        prob = float(sum(w for w, F in zip(*strata(p)[:2]) if F[f]))
        off[f] = off_[f] = 0.0
        without = estimate(replace(p, p_on=off, p_off=off_), seed)
        entry = {"rate": lam * prob}
        for k in OUTPUTS:
            entry[f"share_{k}"] = 1 - without[f"q_{k}"] / whole[f"q_{k}"] if whole[f"q_{k}"] > 0 else 0.0
        if p.parent[f] < 0 or p.p_off[f] == 0:       # P(others | f) needs the parent: present for sure, or none
            if p.parent[f] >= 0:
                on[p.parent[f]] = on_[p.parent[f]] = 1.0
            on[f] = on_[f] = 1.0
            given = estimate(replace(p, p_on=on, p_off=on_), seed)
            entry |= {f"q_{k}": given[f"q_{k}"] for k in OUTPUTS}
        out["hidden"][p.factor_names[f]] = entry
    return out


def input_hashes() -> dict[str, str]:
    """sha256 of the files behind the real world, by path relative to mock-l4/."""
    root = definitions.PARAMS.parents[1]
    files = [_nature.NATURE, definitions.PARAMS / "twin_prior.yaml", definitions.PARAMS / "releases.yaml",
             definitions.WORKPRODUCTS / "cl06_scenarios.yaml", kernels._SRC]
    return {str(f.relative_to(root)): _sha(f) for f in files}


def save_cache() -> dict:
    """Compute the whole table of the real world and write truth.json: cells by hash, and the index release -> LS -> hash."""
    cells, index = _read_cache(), {}
    for release in definitions.RELEASES:
        for hidden in (True, False):
            for ls in definitions.load_ls():
                p = block(release, ls, hidden)
                key = _key(p)
                if key not in cells:
                    cells[key] = estimate(p)
                index.setdefault(f"{release} {'with' if hidden else 'without'} hidden", {})[ls] = key
    used = {k for row in index.values() for k in row.values()}
    CACHE.write_text(json.dumps({"note": "CONFIDENTIAL: true risk of the fictional RX-1. Not for process authors.",
                                 "inputs": input_hashes(), "index": index, "cells": {k: v for k, v in cells.items() if k in used}},
                                indent=1), encoding="utf-8")
    return index


# ---- worlds of the same family (M5, M6, M8) -----------------------------------------------------------------

ENCOUNTERS = ("LS-01", "LS-02", "LS-03", "LS-04", "LS-09")          # RX-1 detects; N2, beta and hidden conditions act here
FAMILY = {                                                          # uniform ranges unless said otherwise
    "wet": (0.58, 0.72),            # deceleration on wet markings / dry, LS-01 and LS-02
    "distance": (0.88, 1.00),       # median of D / assumption of the twin
    "beta": (-0.2, 0.2),
    "nu": (6.0, 12.0),              # Student-t; below 6 the tail alone breaks the criteria
    "xi": (0.0, 0.15),              # generalised Pareto beyond the 5 % quantile
    "cluster": (0.0, 0.2),          # 1 / Gamma shape of the encounters per drive
    "bursts": (0.3, 3.0),           # Gamma shape of the hazardous behaviours per drive
    "rate": (0.85, 1.15),           # encounters per hour / assumption
    "rate_hb": (0.7, 1.2),          # hazardous behaviours per hour / assumption
    "side_effect": (1.0, 1.15),     # HB-2 rate of R1.1 and R1.2 / R1.0
    "inside": (0.15, 0.30),         # share of D that a hidden condition leaves: the claim of the surprise test
    "outside": (0.03, 0.60),        # the same without that promise (M5b)
    "p_novelty": (0.3, 0.9),
    "p_found": (0.90, 0.99),
}


def worlds(seed: int, n: int, inside: bool = True, hidden_rate: tuple[float, float] = (1e-8, 1e-3)) -> list[dict]:
    """n random worlds in the format of nature_params, independent of the world of RX-1.

    Every number that nature may have different from the twin prior is drawn from FAMILY; the tail family of ln D is normal,
    Student-t or generalised Pareto with equal probability. 0 to 3 hidden conditions, each in one encounter scenario, met at
    a rate drawn log-uniformly from hidden_rate (1/h); half of them occur only together with night or a wet road."""
    out = []
    lam = {ls: twin.prior(ls)["lam"] for ls in definitions.load_ls()}
    for k in range(n):
        rng = np.random.default_rng([seed, k])

        def pick(name: str) -> float:
            return float(rng.uniform(*FAMILY[name]))

        line = [{"family": "normal"}, {"family": "t", "nu": pick("nu")},
                {"family": "gpd", "xi": pick("xi"), "tail": 0.05, "side": "low"}][rng.integers(3)]
        wet, distance, beta, shape, bursts, side = (pick(x) for x in ("wet", "distance", "beta", "cluster", "bursts", "side_effect"))
        w = {"id": f"random-{seed}-{k}", "ls": {}}
        for ls in lam:
            if ls in ENCOUNTERS:
                s = {"vars": {LINE: {"p1": twin.prior(ls)["vars"][LINE]["p1"] * distance}}, "line": line, "beta": beta,
                     "cluster": 1 / max(shape, 1e-3), "lam": lam[ls] * pick("rate")}
                if ls in ("LS-01", "LS-02"):
                    s["factors"] = {1: {"mult": {7: wet}}}
            else:
                s = {"cluster": bursts, "lam": lam[ls] * pick("rate_hb")}
            w["ls"][ls] = {"set": s, "hidden": {}}
        w["ls"]["LS-10"]["set"]["line"] = line
        hb2 = w["ls"]["LS-05"]["set"]["lam"]
        for ls in ("LS-05", "LS-06"):
            w["ls"][ls]["set"]["lam"] = {"R1.0": hb2, "R1.1": hb2 * side, "R1.2": hb2 * side}
        for h in range(rng.integers(4)):
            ls = str(rng.choice(ENCOUNTERS))
            parent = int(rng.integers(2)) if rng.random() < 0.5 else None
            p = float(np.exp(rng.uniform(*np.log(hidden_rate)))) / w["ls"][ls]["set"]["lam"]
            if parent is not None:
                p /= twin.prior(ls)["factors"][parent]["p_on"]
            w["ls"][ls]["hidden"][5 + h] = {
                "key": f"unlisted_{h + 1}", "text": f"Condition {h + 1} of a random world", "parent": parent, "p_on": p,
                "p_off": p if parent is None else 0.0, "mult": {LINE: pick("inside" if inside else "outside")},
                "p_novelty": pick("p_novelty"), "p_found": pick("p_found")}
        out.append(w)
    return out


def scale_to(world: dict, ac: str, r: float, release: str = "R1.1", rows: int | None = None) -> dict:
    """The world with the true risk of `release`, hidden conditions included, equal to r times the limit of criterion `ac`.

    All rates of the scenarios of that harm group are multiplied by one factor. Reason: the risk is linear in the rates, so
    one evaluation of the truth is enough and the ratio is exact up to its standard error, while harm per encounter, tail
    and hidden conditions keep their shape. Hidden conditions are met more often by the same factor. LS-05 and LS-06 share
    the rate of HB-2, so scaling one group moves the small HB-2 share of the other. Other criteria may be broken as well."""
    a, group = criteria()[ac], {ls: d["harm_group"] for ls, d in definitions.load_ls().items()}
    lam = _nature.nature_rates(release, world)
    members = [ls for ls in lam if group[ls] == a["harm_group"]]
    now = sum(lam[ls] * _cached(block(release, ls, True, world), rows, 0)[f"q_{a['tier']}"] for ls in members)
    factor = r * a["limit"] / now
    if {"LS-05", "LS-06"} & set(members):
        members = sorted({*members, "LS-05", "LS-06"})
    change = {}
    for ls in members:
        old = _nature.load_world(world)["ls"][ls]["set"].get("lam", twin.prior(ls)["lam"])
        change[ls] = {"set": {"lam": {k: v * factor for k, v in old.items()} if isinstance(old, dict) else old * factor}}
    return definitions.merge(world, {"id": f"{world['id']} x {factor:.4g}", "ls": change})


if __name__ == "__main__":
    if sys.argv[1:] != ["--build"]:
        sys.exit("usage: python3 -m rx1.audit.truth --build")
    save_cache()
