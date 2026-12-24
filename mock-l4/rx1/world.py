"""Definitions of the logical scenarios (work products) + numbers (rx1/params) -> LSParams. Knows nothing about nature.

Numbers of one LS: {vars: {i: {type, p1, p2}}, factors: {f: {p_on, p_off, mult: {i: m}, parent, p_cap}}, corr: [[i, j, rho]],
line: {family, ...}, beta, lam, cluster, label}. Indices are integers as in workproducts/cl06_scenarios.yaml. SI units.
p_cap is optional: a measured (or true) recognition rate that replaces the design value of releases.yaml wherever the release
has a cap for the factor.
"""
from __future__ import annotations

import copy
import functools
import math
import numbers
import pathlib

import numpy as np
import yaml
from scipy import stats
from scipy.special import ndtr, ndtri

from rx1.contracts import LINE, LINE_U, NFAC, NVAR, Injury, Kernel, LSParams, VType

WORKPRODUCTS = pathlib.Path(__file__).resolve().parents[1] / "workproducts"
PARAMS = pathlib.Path(__file__).resolve().with_name("params")
RELEASES = ("R1.0", "R1.1", "R1.2")
RESERVED = "reserved"        # name of a factor index that is free for a condition found later
T_ARR_MIN = 1e-3             # s; "0 = already in the path" in K1. The kernel wants lo > 0 for every time
DIMENSIONED = ("m", "s", "m/s", "m/s²")          # speeds, decelerations, distances, durations: lo > 0 (SPEC 5)
MAY_BE_ZERO = {(Kernel.CROSSING, 2), (Kernel.OBSTACLE, 2)}   # arrival instant of the partner; speed of the vehicle ahead
CAPPED = (Kernel.CROSSING, Kernel.OBSTACLE, Kernel.LATERAL)  # kernels with a speed policy on variable 0
SPEED_IN_D = (Kernel.CROSSING, Kernel.OBSTACLE)              # kernels in which beta acts on variable 9

NUMBER_KEYS = {"vars", "factors", "corr", "line", "beta", "lam", "cluster", "label"}
FACTOR_KEYS = {"p_on", "p_off", "mult", "parent", "p_cap"}
POLICY_KEYS = {"cap", "cap_f", "p_cap", "novelty_cap", "finding_measure", "label"}
LINE_KEYS = {"normal": set(), "t": {"nu"}, "gpd": {"xi", "tail", "side"}}


def require(ok, what: str) -> None:
    if not ok:
        raise ValueError(what)


def known(d: dict, keys: set, where: str) -> None:
    """Every key of d is in keys."""
    require(isinstance(d, dict), f"{where}: must be a mapping")
    require(set(d) <= keys, f"{where}: unknown keys {sorted(map(str, set(d) - keys))}")


# ---- files -------------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=32)
def _parse(path: str, mtime_ns: int):
    return yaml.safe_load(pathlib.Path(path).read_text(encoding="utf-8"))


def read_yaml(path) -> dict:
    """Content of a YAML file; parsed once per version of the file, returned as a copy."""
    path = pathlib.Path(path).resolve()
    return copy.deepcopy(_parse(str(path), path.stat().st_mtime_ns))


def load_ls() -> dict:
    """{LS id: definition from cl06_scenarios.yaml, with the id added as 'id'}."""
    return {ls: {**d, "id": ls} for ls, d in read_yaml(WORKPRODUCTS / "cl06_scenarios.yaml")["scenarios"].items()}


def speed_policy(release: str, ls: str) -> dict:
    """Entry of releases.yaml for one release and LS."""
    releases = read_yaml(PARAMS / "releases.yaml")
    require(release in RELEASES and release in releases, f"unknown release {release!r}")
    require(ls in releases[release], f"releases.yaml: {release} has no entry for {ls}")
    return releases[release][ls]


def findings(release: str, ls: str) -> list[dict]:
    """Conditions found in the field that are listed factors of `ls` in `release` (entries of this and earlier releases)."""
    require(release in RELEASES, f"unknown release {release!r}")
    book = read_yaml(PARAMS / "findings.yaml")
    known(book, set(RELEASES), "findings.yaml")
    out = []
    for r in RELEASES[:RELEASES.index(release) + 1]:
        for e in book.get(r) or []:
            known(e, {"key", "ls", "index"}, f"findings.yaml {r}")
            require(set(e) == {"key", "ls", "index"}, f"findings.yaml {r}: needs key, ls and index")
            if ls in e["ls"]:
                out.append(e)
    index = [e["index"] for e in out]
    require(len(set(index)) == len(index), f"findings.yaml: an index is used twice in {ls}")
    return out


# ---- numbers -----------------------------------------------------------------------------------------------

def merge(base: dict, over: dict) -> dict:
    """Deep merge: mappings are merged key by key, everything else in `over` replaces `base`. Inputs stay unchanged."""
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def rate(params: dict, release: str) -> float:
    """Encounters or HB events per hour for a release."""
    lam = params.get("lam")
    if isinstance(lam, dict):
        known(lam, set(RELEASES), "lam")
        require(release in lam, f"lam: no value for {release}")
        lam = lam[release]
    require(_number(lam) and lam > 0, "lam: must be > 0")
    return float(lam)


def cluster(params: dict) -> float:
    """Shape of the Gamma multiplier per drive (mean 1); inf = pure Poisson."""
    k = params.get("cluster", math.inf)
    require(isinstance(k, numbers.Real) and k > 0, "cluster: must be > 0")
    return float(k)


def line_table(spec: dict | None) -> np.ndarray | None:
    """z = line_z(u) on LINE_U for a tail family; None = normal.

    t:   Student-t with nu > 2 degrees of freedom, scaled to variance 1.
    gpd: normal, but beyond the quantile `tail` on `side` (low or high) the exceedance y follows a generalised Pareto
         distribution, P(Y > y) = tail (1 + xi y / s)^(-1/xi), with s = tail / phi(z0) so that the density is continuous.
         Mean and variance are not standardised.
    """
    spec = spec or {"family": "normal"}
    family = spec.get("family")
    require(family in LINE_KEYS, f"line: unknown family {family!r}")
    require(set(spec) == LINE_KEYS[family] | {"family"}, f"line: {family} needs exactly {sorted(LINE_KEYS[family])}")
    if family == "normal":
        return None
    p = ndtr(-np.abs(LINE_U))                       # probability of the nearer tail: keeps its precision at |u| = 9
    if family == "t":
        nu = spec["nu"]
        require(_number(nu) and nu > 2, "line: nu must be > 2")
        return np.sign(LINE_U) * -stats.t.ppf(p, nu) / math.sqrt(nu / (nu - 2))
    xi, tail, side = spec["xi"], spec["tail"], spec["side"]
    require(_number(xi) and -0.5 < xi < 0.5, "line: xi must be in (-0.5, 0.5)")
    require(_number(tail) and 0 < tail < 0.5, "line: tail must be in (0, 0.5)")
    require(side in ("low", "high"), "line: side must be low or high")
    z0 = ndtri(tail)
    s = tail / (math.exp(-0.5 * z0 * z0) / math.sqrt(2 * math.pi))
    low = LINE_U.copy()                             # built for the low side; the high side is its mirror image
    beyond = LINE_U < z0
    ln = np.log(tail / p[beyond])                   # > 0
    low[beyond] = z0 - s * (ln if xi == 0 else np.expm1(xi * ln) / xi)
    return low if side == "low" else -low[::-1]


def _number(v) -> bool:
    return isinstance(v, numbers.Real) and not isinstance(v, bool) and math.isfinite(v)


def probability(v, where: str) -> float:
    require(_number(v) and 0 <= v <= 1, f"{where}: not a probability")
    return float(v)


def _ranges(ls_def: dict, kernel: Kernel) -> tuple[np.ndarray, np.ndarray]:
    """lo, hi of the work product, with the rule lo > 0 (SPEC 5)."""
    ls, var = ls_def["id"], ls_def["variables"]
    lo, hi = (np.array([float(var[i][k]) for i in range(NVAR)]) for k in ("lo", "hi"))
    for i in range(NVAR):
        require(lo[i] <= hi[i], f"{ls} variable {i}: lo > hi")
        if var[i]["used"] and var[i]["unit"] in DIMENSIONED:
            zero_ok = (kernel, i) in MAY_BE_ZERO
            require(lo[i] > 0 or (zero_ok and lo[i] == 0), f"{ls} variable {i}: lo must be > 0")
    if kernel == Kernel.CROSSING:
        lo[2] = max(lo[2], T_ARR_MIN)
    require(kernel != Kernel.REAR_END or lo[2] >= 4.0, f"{ls} variable 2: HB-2 starts at 4 m/s²")
    return lo, hi


def _variables(ls_def: dict, spec: dict, lo, hi) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """vtype, p1, p2 of all variables; an unused variable is the constant 1."""
    ls, var = ls_def["id"], ls_def["variables"]
    used = {i for i in range(NVAR) if var[i]["used"]}
    require(set(spec) == used, f"{ls} vars: needs exactly the used variables {sorted(used)}, got {list(spec)}")
    vtype, p1, p2 = np.zeros(NVAR, np.int32), np.ones(NVAR), np.zeros(NVAR)
    for i, v in spec.items():
        where = f"{ls} variable {i} ({var[i]['name']})"
        known(v, {"type", "p1", "p2"}, where)
        name = str(v.get("type")).upper()
        require(name in VType.__members__, f"{where}: unknown type {v.get('type')!r}")
        t, a, b = VType[name], v.get("p1"), v.get("p2", 0.0 if name == "CONST" else None)
        require(_number(a) and _number(b), f"{where}: p1, p2 must be numbers")
        require(lo[i] <= a <= hi[i], f"{where}: p1 = {a} is outside [{lo[i]}, {hi[i]}]")
        if t == VType.UNIFORM:
            require(a < b <= hi[i], f"{where}: uniform needs p1 < p2 <= hi")
        elif t != VType.CONST:
            require(b > 0, f"{where}: spread p2 must be > 0")
        vtype[i], p1[i], p2[i] = t, a, b
    require(vtype[LINE] == VType.LOGNORMAL, f"{ls}: the line variable must be lognormal (SPEC 5)")
    return vtype, p1, p2


def _factors(ls_def: dict, spec: dict) -> dict:
    """p_on, p_off, parent, mult, factor_names; an index without a condition never occurs."""
    ls, var, defined = ls_def["id"], ls_def["variables"], ls_def["factors"]
    listed = {f for f in range(NFAC) if defined[f]["name"] != RESERVED}
    require(set(spec) == listed, f"{ls} factors: needs exactly {sorted(listed)}, got {list(spec)}")
    out = dict(p_on=np.zeros(NFAC), p_off=np.zeros(NFAC), parent=np.full(NFAC, -1, np.int32), mult=np.ones((NFAC, NVAR)),
               factor_names=tuple(defined[f]["name"] if f in listed else "" for f in range(NFAC)))
    for f, v in spec.items():
        where = f"{ls} factor {f} ({defined[f]['name']})"
        known(v, FACTOR_KEYS, where)
        parent = v["parent"] if "parent" in v else defined[f].get("parent")
        if parent is not None:
            require(parent in listed and parent < f, f"{where}: parent must be a listed factor with a smaller index")
            out["parent"][f] = parent
        out["p_on"][f] = probability(v.get("p_on"), f"{where} p_on")
        out["p_off"][f] = probability(v.get("p_off", None if parent is not None else v["p_on"]), f"{where} p_off")
        probability(v.get("p_cap", 0.0), f"{where} p_cap")
        for i, m in v.get("mult", {}).items():
            require(i in range(NVAR) and var[i]["used"], f"{where}: multiplier on the unused variable {i!r}")
            require(_number(m) and m > 0, f"{where}: multiplier of variable {i} must be > 0")
            out["mult"][f, i] = m
    if "exactly_one_of" in ls_def:
        a, b = (next(f for f in listed if defined[f]["name"] == n) for n in ls_def["exactly_one_of"])
        require(out["parent"][b] == a and out["p_on"][b] == 0 and out["p_off"][b] == 1,
                f"{ls}: exactly one of factors {a} and {b} is present, so p_on[{b}] = 0 and p_off[{b}] = 1")
    return out


def _chol(ls_def: dict, corr: list, vtype) -> np.ndarray:
    ls, r = ls_def["id"], np.eye(NVAR)
    for i, j, rho in corr:
        require(i in range(LINE) and j in range(LINE) and i != j, f"{ls} corr: bad pair ({i}, {j}); variable {LINE} is independent")
        require(vtype[i] != VType.CONST and vtype[j] != VType.CONST, f"{ls} corr: ({i}, {j}) contains a constant")
        require(r[i, j] == 0, f"{ls} corr: pair ({i}, {j}) given twice")
        require(_number(rho) and -1 < rho < 1, f"{ls} corr: |rho| must be < 1")
        r[i, j] = r[j, i] = rho
    require(np.linalg.eigvalsh(r)[0] > 1e-9, f"{ls} corr: the correlation matrix is not positive definite")
    return np.linalg.cholesky(r)


def _caps(ls_def: dict, policy: dict, spec: dict, names, lo0: float, hi0: float) -> dict:
    """cap, cap_f, p_cap; no cap = the upper limit of the speed. p_cap in the numbers replaces the design value."""
    ls = ls_def["id"]
    known(policy, POLICY_KEYS, f"{ls} policy")
    cap, cap_f, p_cap = policy.get("cap"), policy.get("cap_f", {}), policy.get("p_cap", {})
    require(ls_def["speed_policy"] or (cap is None and not cap_f), f"{ls}: no speed policy acts on this scenario")
    require(set(cap_f) == set(p_cap), f"{ls} policy: cap_f and p_cap need the same factors")
    out = dict(cap=float(hi0 if cap is None else cap), cap_f=np.full(NFAC, float(hi0)), p_cap=np.zeros(NFAC))
    for f, v in cap_f.items():
        require(f in range(NFAC) and names[f], f"{ls} policy: factor {f!r} does not exist")
        out["cap_f"][f], out["p_cap"][f] = v, probability(spec[f].get("p_cap", p_cap[f]), f"{ls} p_cap[{f}]")
    for v in (out["cap"], *out["cap_f"]):
        require(_number(v) and lo0 <= v <= hi0, f"{ls} policy: cap {v} is outside [{lo0}, {hi0}] m/s")
    return out


def with_factor(ls_def: dict, index: int, name: str) -> dict:
    """The definition with a condition in the free factor `index` (found in the field, or hidden in nature)."""
    require(index in range(NFAC) and ls_def["factors"][index]["name"] == RESERVED, f"{ls_def['id']}: factor {index!r} is not free")
    return {**ls_def, "factors": {**ls_def["factors"], index: {"name": name, "parent": None}}}


def with_cap(policy: dict, index: int, cap: float, p_cap: float) -> dict:
    """The speed policy with one more factor cap (m/s) and its recognition probability."""
    return merge({"cap_f": {}, "p_cap": {}, **policy}, {"cap_f": {index: cap}, "p_cap": {index: p_cap}})


def build(ls_def: dict, release: str, params: dict, policy: dict | None = None) -> LSParams:
    """Parameter block from a definition (load_ls) and a complete set of numbers.

    policy: {cap, cap_f, p_cap} of the release; default is the entry of releases.yaml. Everything is checked; an unknown
    key or an impossible number raises ValueError. Rates and clustering are checked too, but are not part of the block."""
    ls, kernel = ls_def["id"], Kernel(ls_def["kernel"])
    known(params, NUMBER_KEYS, f"{ls} numbers")
    policy = speed_policy(release, ls) if policy is None else policy
    lo, hi = _ranges(ls_def, kernel)
    vtype, p1, p2 = _variables(ls_def, params["vars"], lo, hi)
    factors = _factors(ls_def, params["factors"])
    beta = params.get("beta", 0.0)
    require(_number(beta), f"{ls} beta: must be a number")
    require(beta == 0 or (kernel in SPEED_IN_D and ls_def["speed_policy"]), f"{ls} beta: the speed of RX-1 does not act on variable 9 here")
    require(not ls_def["speed_policy"] or kernel in CAPPED, f"{ls}: kernel {kernel.name} has no speed policy")
    rate(params, release)
    cluster(params)
    return LSParams(ls=ls, kernel=kernel, harm_group=ls_def["harm_group"], injury=Injury[ls_def["injury"]],
                    vtype=vtype, p1=p1, p2=p2, lo=lo, hi=hi, chol=_chol(ls_def, params.get("corr", []), vtype),
                    line_table=line_table(params.get("line")), beta=float(beta), L_e=float(ls_def["L_e"]),
                    L_p=float(ls_def.get("L_p", 0.0)), hb_event=ls_def["mode"] == "hb_event",
                    **_caps(ls_def, policy, params["factors"], factors["factor_names"], lo[0], hi[0]), **factors)


def final_x(p: LSParams, values, F, C) -> np.ndarray:
    """Final variables from values before the factor multipliers: multipliers, clip, caps, beta, as in kernels.eval_u."""
    x = np.array(values, float)
    F, C = np.asarray(F, bool), np.asarray(C, bool)
    for f in range(NFAC):
        x[F[:, f]] *= p.mult[f]
    x = np.clip(x, p.lo, p.hi)
    if p.kernel in CAPPED:
        x[:, 0] = np.minimum(x[:, 0], p.cap)
        for f in range(NFAC):
            on = F[:, f] & C[:, f]
            x[on, 0] = np.minimum(x[on, 0], p.cap_f[f])
    if p.beta != 0 and p.kernel in SPEED_IN_D:
        x[:, LINE] = np.clip(x[:, LINE] * (x[:, 0] / 10.0) ** p.beta, p.lo[LINE], p.hi[LINE])
    return x
