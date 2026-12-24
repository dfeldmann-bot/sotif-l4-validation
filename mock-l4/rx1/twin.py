"""The team's simulator: kernels with the team's own numbers. Knows nothing about nature.

prior      assumptions before any data (rx1/params/twin_prior.yaml)
params     parameter block for a release, optionally with estimates from logs and proving ground
residuals  distance of a logged encounter from the prior, used by the surprise test
"""
from __future__ import annotations

import numpy as np

from rx1 import kernels, world
from rx1.contracts import LINE, Kernel, LSParams, VType

# variables that describe the system (or the driver) and are replaced by their medians in the margin residual. Variable 9 keeps
# its logged value there: r9 watches it, and its wide spread would hide a braking distance that is too long.
SYSTEM_VARIABLES = {Kernel.CROSSING: (6, 7), Kernel.REAR_END: (2,), Kernel.OBSTACLE: (6, 7), Kernel.LATERAL: (3,), Kernel.FALSE_START: (7,)}
STEP, FLOOR = 3.0, 0.3       # the spread of g is a third of its change over 3 standard deviations; at least 0.3 m (ASSUMPTION)


def prior(ls: str) -> dict:
    """Numbers of one LS before any data."""
    numbers = world.read_yaml(world.PARAMS / "twin_prior.yaml")["ls"]
    world.require(ls in numbers, f"unknown scenario {ls!r}")
    return numbers[ls]


def params(release: str, ls: str, estimates: dict | None = None) -> LSParams:
    """Block of the twin: prior, overridden by `estimates` (same format, may be partial).

    factors[f].p_cap in the estimates replaces the design value of the recognition rate, e.g. by its lower bound.
    A condition from findings.yaml becomes a factor: `estimates` must then hold factors[index] with p_on, p_off, mult and,
    if credit is taken for its cap, p_cap.
    The novelty cap of a release never enters the twin: detector and novelty monitor can fail together (SPEC 4)."""
    ls_def, policy = world.load_ls()[ls], world.speed_policy(release, ls)
    numbers = world.merge(prior(ls), estimates or {})
    for found in world.findings(release, ls):
        i = found["index"]
        world.require(i in numbers["factors"], f"{ls}: {release} lists '{found['key']}', but the estimates have no factor {i}")
        ls_def = world.with_factor(ls_def, i, found["key"])
        policy = finding_policy(policy, i, 0.0)
    return world.build(ls_def, release, numbers, policy)


def finding_policy(policy: dict, index: int, p_cap: float) -> dict:
    """Speed policy with the cap for a condition found in the field, if the release has one."""
    return world.with_cap(policy, index, policy["finding_measure"]["cap"], p_cap) if "finding_measure" in policy else policy


def residuals(ls: str, X, F, g) -> tuple[np.ndarray, np.ndarray]:
    """(r9, rg) of logged encounters against the prior, a fixed reference.

    X [n, 10] final variables, F [n, 8] listed factors, g [n] margin, all as logged.
    r9 = (ln x9 - median of ln x9 given the factors and the speed) / p2.
    rg = (g - g0) / spread, without unit: g0 = margin of the same encounter, with its logged x9, with the other system variables
    at their medians given the factors; spread = what these variables change in g in this encounter (root of the sum of squares).
    Multipliers come from the prior; a condition listed later has none there."""
    p = world.build(world.load_ls()[ls], world.RELEASES[0], prior(ls), {})
    X, F, g = np.asarray(X, float), np.asarray(F, bool), np.asarray(g, float)
    r9 = (np.log(X[:, LINE] / p.p1[LINE]) - F @ np.log(p.mult[:, LINE]) - p.beta * np.log(X[:, 0] / 10.0)) / p.p2[LINE]

    def margin(change: int = -1, sign: int = 0) -> np.ndarray:
        x = X.copy()
        for v in SYSTEM_VARIABLES[p.kernel]:
            z = STEP * sign if v == change else 0.0
            value = p.p1[v] * np.exp(p.p2[v] * z) if p.vtype[v] == VType.LOGNORMAL else p.p1[v] + p.p2[v] * z
            x[:, v] = np.clip(value * np.exp(F @ np.log(p.mult[:, v])), p.lo[v], p.hi[v])
        return kernels.eval_x(p, x)["g"]

    g0 = margin()
    steps = [np.maximum(abs(margin(v, -1) - g0), abs(margin(v, 1) - g0)) / STEP for v in SYSTEM_VARIABLES[p.kernel]]
    return r9, (g - g0) / np.sqrt(FLOOR**2 + np.sum(np.square(steps), axis=0))
