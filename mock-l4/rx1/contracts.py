"""Shared data types. Owned by the overseer; implementers import, never edit.

Units: SI inside the kernels (m, s, m/s, m/s^2), rates per hour of driving, injury speeds in km/h or mph as noted.
Conventions for arrays: rows are encounters, columns are variables (NVAR) or factors (NFAC).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum, IntEnum

import numpy as np

NVAR = 10   # continuous variables per encounter; index 9 is the line variable (independent of the others)
NFAC = 8    # binary factors per encounter
LINE = 9    # index of the line variable
TIERS = ("serious", "fatal")                      # serious = MAIS3+ or fatal
GROUPS = ("pedestrian", "two_wheeler", "occupant")
V_FLOOR_KMH = 5.0                                 # no injury below this speed (ASSUMPTION, SPEC 5)
T_HB = 2.0                                        # "does not yield" time window, s
LINE_U = np.linspace(-9.0, 9.0, 3601)             # grid of the line table; linear interpolation, clamped at the ends
SCALE = 100.0                                     # RX-1 rates = SCALE x realistic order of magnitude (SPEC 4)


class Kernel(IntEnum):
    CROSSING = 1
    REAR_END = 2
    OBSTACLE = 3
    LATERAL = 4
    FALSE_START = 5


class Verdict(str, Enum):
    ACCEPT = "accept"
    CONDITIONAL = "conditional"
    REJECT = "reject"


class VType(IntEnum):
    CONST = 0       # p1
    NORMAL = 1      # p1 + p2*u
    LOGNORMAL = 2   # p1 * exp(p2*u), p1 = median
    UNIFORM = 3     # p1 + (p2 - p1) * Phi(u)


class Injury(IntEnum):
    PED = 1                # speed = v_imp in km/h, age
    CYC = 2                # speed = v_imp in km/h, age
    OCC_REAR_FRONT = 3     # one occupant struck from behind, one in the striking car (K2, K3)
    OCC_FRONT_FRONT = 4    # two occupants, frontal curves (K1, K4)


@dataclass(frozen=True)
class LSParams:
    """Everything one logical scenario needs, for one world (nature or twin) and one release."""
    ls: str
    kernel: Kernel
    harm_group: str
    injury: Injury
    vtype: np.ndarray    # int32 [NVAR]
    p1: np.ndarray       # [NVAR]
    p2: np.ndarray       # [NVAR]
    lo: np.ndarray       # [NVAR] clip after factor multipliers
    hi: np.ndarray       # [NVAR]
    chol: np.ndarray     # [NVAR, NVAR] lower triangular; row LINE is the unit vector
    p_on: np.ndarray     # [NFAC] P(factor = 1 | parent = 1 or no parent)
    p_off: np.ndarray    # [NFAC] P(factor = 1 | parent = 0)
    parent: np.ndarray   # int32 [NFAC] index < own index, or -1
    mult: np.ndarray     # [NFAC, NVAR] multiplies the variable when the factor is 1
    cap: float           # upper limit on variable 0 for K1/K3/K4 (speed policy of the release), m/s
    cap_f: np.ndarray    # [NFAC] upper limit on variable 0 when the factor is present and recognised, m/s
    p_cap: np.ndarray    # [NFAC] P(recognised | factor present)
    line_table: np.ndarray | None = None  # z = line_z(u) on LINE_U; None = identity (normal tail)
    beta: float = 0.0     # K1, K3: D is multiplied by (v0/10)**beta, after v0 is capped
    L_e: float = 0.0      # K1: length of the ego vehicle that can be hit, m (0 = front impacts only)
    L_p: float = 0.0      # K1: length of the partner, m, if W does not contain it
    hb_event: bool = False   # the LS counts events of a hazardous behaviour: hb is true in every row (needed for K3)
    factor_names: tuple[str, ...] = ("",) * NFAC
    hidden: tuple[int, ...] = ()          # indices of hidden factors (nature only)

    def without_hidden(self) -> "LSParams":
        """The same block with every hidden factor switched off."""
        on, off = self.p_on.copy(), self.p_off.copy()
        for i in self.hidden:
            on[i] = off[i] = 0.0
        return replace(self, p_on=on, p_off=off, hidden=())


@dataclass(frozen=True)
class MCResult:
    """Sums over n independent encounters.

    k_* are thinned counts: each run draws harm yes/no with probability p / b_*, so that
    b_* x Clopper-Pearson(k_*, n) is an exact upper bound on the mean harm probability.
    b_* is an upper limit of p on the clipped parameter box (rx1.kernels.injury_sup)."""
    n: int
    n_hb: int
    n_coll: int
    sum_serious: float
    sum_fatal: float
    sum_serious2: float
    sum_fatal2: float
    k_serious: int
    k_fatal: int
    b_serious: float = 1.0
    b_fatal: float = 1.0


# ---- What the process may see of nature -------------------------------------------------------------------

LOG_COLUMNS = ("x0", "x1", "x2", "x3", "x4", "x5", "x6", "x7", "x8", "x9",   # variables after factors, cap and beta
               "g", "hb", "coll", "drive")                                    # margin, flags, drive id


@dataclass(frozen=True)
class EncounterLog:
    """Field data of one LS, one release. Contains no hint of hidden conditions except through `reviewed`."""
    ls: str
    release: str
    hours: float
    n: int                       # encounters or HB events counted in `hours`
    n_hb: int
    n_coll: int
    sample: np.ndarray           # [<= 1e5, len(LOG_COLUMNS)] simple random sample of the encounters
    sample_f: np.ndarray         # bool [same rows, NFAC] listed factors only; unlisted columns are always False
    extremes: np.ndarray         # the 2,000 encounters with the most dangerous standardised residual of x9:
                                 #   smallest ln x9 for K1 and K3, largest for K2, K4, K5; plus the 2,000 smallest residuals of g
    extremes_f: np.ndarray
    per_drive: np.ndarray        # [drives, 2] hours and number of encounters per drive (clustering)
    reviewed: tuple[dict, ...] = ()   # surprises after review: {"row": index into extremes, "unlisted": bool, "description": str}
    sample_c: np.ndarray | None = None   # bool, as sample_f: RX-1 recognised the listed factor (gives the bound on p_cap, R-09)
    combos: np.ndarray | None = None     # the first 100 encounters of every combination of listed factors, columns as in `sample`;
    combos_f: np.ndarray | None = None   #   so that a rare combination has rows of its own (TEST-101)


@dataclass(frozen=True)
class ProvingGround:
    """Paired runs: the same case in nature and in the twin."""
    ls: np.ndarray               # str [n]
    case: np.ndarray             # [n, NVAR] commanded variables
    factors: np.ndarray          # bool [n, NFAC] listed factors commanded
    a_real: np.ndarray           # achieved deceleration, m/s^2
    t_sys_real: np.ndarray       # measured latency, s
    g_real: np.ndarray           # measured margin


@dataclass(frozen=True)
class ACResult:
    group: str
    tier: str
    limit: float                 # A, 1/h
    total_upper: float           # left side of condition (1), 1/h
    unknown_term: float          # U_s, 1/h
    per_ls: dict[str, float]     # lam^U * q^U per LS, 1/h
    ls_limit: dict[str, float]   # 3 * b_k,s per LS, 1/h
    passed: bool


@dataclass(frozen=True)
class ProgrammeResult:
    release: str
    seed: int
    attempt: int                 # 1, 2, 3: decides the error share
    verdict: Verdict             # risk outcome: conditions (1), (2) and the checks the mock can run; compared with the truth
    ac: tuple[ACResult, ...]
    recommendation: Verdict = Verdict.CONDITIONAL   # release recommendation; never better than CONDITIONAL here (R-08)
    conditions: tuple[str, ...] = ()      # for CONDITIONAL
    failed_checks: tuple[str, ...] = ()   # names from rx1.process.checks
    evidence: dict[str, str] = field(default_factory=dict)   # step -> sha256 of its evidence file


# ---- Work product identifiers (mock-l4/workproducts/*.yaml) -----------------------------------------------
# ---- Evidence files (mock-l4/evidence/<release>/<step>.json) ----------------------------------------------
# {"release": str, "step": str, "seed": int, "attempt": int, "plan_hash": sha256, "input_hashes": {path or step: sha256},
#  "counts": {...}, "result": {...}, "labels": {result key: "sourced:<id>" | "derived" | "ASSUMPTION" | "synthetic"},
#  "work_products": [ids], "checks": {check name: true | false}}; floats rounded to 6 significant digits (R-08)
EVIDENCE_STEPS = ("plan", "exposure", "credibility", "known", "random", "surprise", "verdict", "operation")

ID_PATTERNS = {
    "HB": r"HB-\d", "HE": r"HE-\d\.\d", "AC": r"AC-(ped|two|occ)-(serious|fatal)", "LS": r"LS-\d\d",
    "TC": r"TC-\d\d", "FI": r"FI-\d\d", "MOD": r"MOD-\d\d", "REQ": r"REQ-\d\d\d", "VT": r"VT-\d\d",
    "TEST": r"TEST-\d\d\d", "EV": r"EV-[a-z0-9-]+", "CLAIM": r"C-\d+(\.\d+)*", "DEF": r"DF-\d\d", "SPI": r"SPI-\d\d",
    "OPEN": r"OPEN-\d\d", "CL": r"CL-\d+\.\d+[a-z]?",
}
ALPHA_PER_ATTEMPT = {1: 0.01, 2: 0.02, 3: 0.02}   # error rate per AC and release attempt (SPEC 4)


@dataclass(frozen=True)
class Estimate:
    """Result of a method that estimates or bounds a small probability."""
    method: str
    p_hat: float
    upper: float            # one-sided upper bound at `conf`
    conf: float
    n: int                  # model evaluations used
    valid: bool             # True only if `upper` holds without assuming that no failure region was missed
    assumptions: tuple[str, ...] = ()
    diagnostics: dict | None = None
