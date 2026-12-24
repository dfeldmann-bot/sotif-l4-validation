"""Clause 13: the field process, ready before release. Limits come from the verdict of the running release; monitor() applies them.

Every indicator asks whether a rate or probability that the argument assumed is still true. It is looked at after every drive, so the tests
are e-processes: an alarm at 1 / alpha is wrong with probability alpha at most, however often somebody looks. Rates per hour.
"""
from __future__ import annotations

import numpy as np

from rx1 import twin, world
from rx1.contracts import LINE, LOG_COLUMNS, NVAR, EncounterLog
from rx1.process.unknown import FACTOR_KEY, _found_by_test
from rx1.stats.bounds import clopper_pearson_upper
from rx1.stats.sequential import e_value_mixture

ERROR_RATE = 0.05            # per claim and year, divided over its indicators (cl13_operation)
REVIEW_DAYS = 7.0
SEEN_AT_LEAST = 0.15         # share of the expected detection distance below which the harm cap does not hold (SPI-13)
FLEET = {"vehicles": 100, "hours_per_year": 4_000}
BETS = np.array([0.02, 0.05, 0.1, 0.2, 0.35, 0.5, 0.7, 0.9])     # shares of the largest admissible bet; the e-process is their mean
NOT_LOGGED = {"SPI-07": "the mock log shows contacts, not injuries", "SPI-08": "the mock logs only encounters of the rule", "SPI-09": "no ODD monitor in the mock",
              "SPI-10": "no supervision in the mock", "SPI-12": "speed of the process: rehearsal only", "SPI-14": "the verdict is computed again with the field rates",
              "SPI-15": "the mock logs every road user"}
RATES = {"SPI-04": {"HB-2": "LS-05"}, "SPI-05": {"HB-3": "LS-07", "HB-4": "LS-08", "HB-7 (approaching vehicles)": "LS-10"},
         "SPI-06": {ls: ls for ls in ("LS-01", "LS-02", "LS-03", "LS-04", "LS-09")}}
HB1 = ("LS-01", "LS-02", "LS-03", "LS-04")


def field_plan(plan: dict, exposure: dict, random: dict, surprise: dict, logs: dict[str, EncounterLog]) -> dict:
    """Limits of all indicators that the log can feed, error rate of each test, planned reaction and expected harm before an alarm."""
    spi = world.read_yaml(world.WORKPRODUCTS / "cl13_operation.yaml")["indicators"]
    per_claim = {c: sum(c in v["claims"] for v in spi.values()) for v in spi.values() for c in v["claims"]}
    share = lambda k, tests: ERROR_RATE / max(per_claim[c] for c in spi[k]["claims"]) / tests
    hit = min(plan["reserve"]["unlisted"] * c["limit"] * surprise["terms"][f"{c['group']}, {c['tier']}"]["power_lower"] / plan["surprise"]["harm_cap"][c["group"]][c["tier"]]
              for c in plan["criteria"].values())
    ind = {"SPI-01": {"limit": {"unlisted conditions, 1/h": hit}, "rule": f"every single one is examined within {REVIEW_DAYS:.0f} days; e-process against the limit", "alpha": share("SPI-01", 1)},
           "SPI-02": {"limit": {ls: 2 * 2 * plan["surprise"]["capacity"] / (plan["scenarios"][ls]["lam_plan"] * plan["hours"]) for ls in plan["surprise"]["scope"]},
                      "rule": "e-process on surprises per encounter against twice the frozen expectation", "alpha": share("SPI-02", len(plan["surprise"]["scope"]))},
           "SPI-03": {"limit": {ls: float(clopper_pearson_upper(logs[ls].n_hb, logs[ls].n, exposure["scenarios"][ls]["confidence"])) for ls in HB1},
                      "rule": "e-process on HB-1 per encounter against the release bound", "alpha": share("SPI-03", len(HB1))},
           "SPI-11": {"limit": {ls: _low_quantile(logs[ls]) for ls in ("LS-01", "LS-02")}, "rule": "share of wet approaches below this deceleration (5 % in the drive) is above 5 %, exact bound",
                      "alpha": share("SPI-11", 2)},
           "SPI-13": {"limit": {"share of the expected detection distance": SEEN_AT_LEAST}, "rule": "the first unlisted condition below it", "alpha": None}}
    for k, tests in RATES.items():
        ind[k] = {"limit": {name: exposure["scenarios"][ls]["rate_upper"] for name, ls in tests.items()}, "rule": "e-process over drives against the release bound of the rate",
                  "alpha": share(k, len(tests))}
    for k, v in ind.items():
        v |= {"claims": spi[k]["claims"], "action": spi[k]["action"], "owner": spi[k]["owner"]}
    weekly = FLEET["vehicles"] * FLEET["hours_per_year"] * REVIEW_DAYS / 365.0
    harm = {}
    for g in ("pedestrian", "two_wheeler", "occupant"):
        t, h = surprise["terms"][f"{g}, serious"], plan["surprise"]["harm_cap"][g]["serious"]
        per_hour = plan["reserve"]["unlisted"] * next(c["limit"] for c in plan["criteria"].values() if (c["group"], c["tier"]) == (g, "serious"))
        harm[g] = {"until_first_find": h / max(t["power_lower"], 1e-9), "during_the_review_at_the_reserve": per_hour * weekly}
    return {"release": plan["release"], "indicators": dict(sorted(ind.items())), "not_in_the_mock_log": NOT_LOGGED, "fleet": FLEET, "expected_serious_harms_before_reaction": harm,
            "surprise_levels": plan["surprise"]["levels"], "scope": plan["surprise"]["scope"], "labels": {"fleet": "synthetic", "error_rate": "synthetic", "limits": "derived"}}


def _low_quantile(log: EncounterLog) -> float:
    wet = log.sample_f[:, 1]
    return float(np.quantile(log.sample[wet, 7], 0.05)) if wet.sum() >= 100 else 0.0


def betting(counts: np.ndarray, hours: np.ndarray, limit: float) -> np.ndarray:
    """ln of an e-process after every drive, for the hypothesis 'expected events per drive <= limit x hours'.

    Each factor is 1 + kappa (x - m) with x = min(count, c) / c in [0, 1] and m = limit x hours / c, so its mean is at most 1 for any
    distribution of the counts: clustering inside a drive cannot cause false alarms. The mean over several kappa is an e-process too."""
    top = max(1.0, np.ceil(limit * hours.max() + 6 * np.sqrt(limit * hours.max())))
    x, m = np.minimum(counts, top) / top, limit * hours / top
    if m.max() >= 1:
        raise ValueError("limit too large for one drive")
    kappa = BETS / m.max() if m.max() > 0.5 else BETS * min(1 / m.max(), 20.0)
    ln = np.cumsum(np.log1p(kappa[:, None] * (x - m)), axis=1)
    top_ln = ln.max(axis=0)
    return top_ln + np.log(np.exp(ln - top_ln).mean(axis=0))


def monitor(log, plan: dict) -> list[dict]:
    """Alarms of a field log, in the order of time: [{spi, what, hour, value, action, kind}].

    log: {LS: EncounterLog}, or a list of such logs for consecutive periods (months). plan: the result of field_plan(). Indicators on
    rates are followed drive by drive; those on shares are looked at after each period, because the log gives totals only."""
    periods, ind, alarms, start = log if isinstance(log, (list, tuple)) else [log], plan["indicators"], [], 0.0

    def alarm(spi, what, hour, value, kind):
        if not any(a["spi"] == spi and a["what"] == what for a in alarms):
            alarms.append({"spi": spi, "what": what, "hour": float(hour), "value": float(value), "kind": kind, "action": ind[spi]["action"]})

    drives = {ls: [np.vstack([p[ls].per_drive for p in periods])] for ls in periods[0]}
    for spi, tests in RATES.items():
        for name, ls in tests.items():
            d = drives[ls][0]
            ln = betting(d[:, 1], d[:, 0], ind[spi]["limit"][name])
            over = np.flatnonzero(ln >= np.log(1 / ind[spi]["alpha"]))
            if len(over):
                alarm(spi, name, d[:over[0] + 1, 0].sum(), np.exp(min(ln[over[0]], 700.0)), "statistical")
    total, met, finds = {}, {}, 0
    for period in periods:
        hours = period[plan["scope"][0]].per_drive[:, 0]
        ends = start + np.cumsum(hours)
        found = []
        for ls in plan["scope"]:
            L = period[ls]
            X, F = L.extremes, L.extremes_f
            hit = _found_by_test(ls, X[:, :NVAR], F, X[:, LOG_COLUMNS.index("g")], {"surprise": {"levels": plan["surprise_levels"]}}, L)[0]
            r9 = twin.residuals(ls, X[:, :NVAR], F, X[:, LOG_COLUMNS.index("g")])[0]
            seen = np.exp(r9 * twin.prior(ls)["vars"][LINE]["p2"])
            for i in np.flatnonzero(hit):
                if L.reviewed[i]["unlisted"]:
                    found.append((ends[int(X[i, LOG_COLUMNS.index("drive")])], ls, L.reviewed[i]["description"], seen[i]))
            for spi, k, n in (("SPI-02", int(hit.sum()), L.n), ("SPI-03", L.n_hb, L.n)):
                if ls in ind[spi]["limit"]:
                    a, b = total.get((spi, ls), (0, 0))
                    total[spi, ls] = (a + k, b + n)
                    value = e_value_mixture(a + k, b + n, ind[spi]["limit"][ls], 1.0, 1.0 / ind[spi]["limit"][ls])
                    if value >= 1 / ind[spi]["alpha"]:
                        alarm(spi, ls, ends[-1], value, "statistical")
            if ls in ind["SPI-11"]["limit"]:
                wet = L.sample_f[:, 1]
                a, b = met.get(ls, (0, 0))
                met[ls] = (a + int((L.sample[wet, 7] < ind["SPI-11"]["limit"][ls]).sum()), b + int(wet.sum()))
                k, n = met[ls]
                low = 1 - float(clopper_pearson_upper(n - k, n, 1 - ind["SPI-11"]["alpha"])) if n else 0.0
                if low > 0.05:
                    alarm("SPI-11", ls, ends[-1], low, "statistical")
        for hour, ls, text, left in sorted(found):
            finds += 1
            for key in FACTOR_KEY.findall(text):
                alarm("SPI-01", f"{key} in {ls}", hour, finds, "single find")
            if left < SEEN_AT_LEAST:
                alarm("SPI-13", ls, hour, left, "single find")
            limit = ind["SPI-01"]["limit"]["unlisted conditions, 1/h"]
            value = e_value_mixture(finds, hour, limit, 1.0, 1.0 / limit)
            if value >= 1 / ind["SPI-01"]["alpha"]:
                alarm("SPI-01", "rate above the reserve", hour, value, "statistical")
        start = ends[-1]
    return sorted(alarms, key=lambda a: a["hour"])


def rehearsal(plan: dict) -> dict:
    """TEST-902 with an explicit model of the process (synthetic): one invented alarm, one restriction to 100 vehicles.

    Decision of the duty officer: lognormal, median 20 min, spread 0.3; confirmation of a vehicle: lognormal, median 5 s, spread 0.5."""
    rng = np.random.default_rng([plan["seeds"]["field"], 902])
    levels = world.read_yaml(world.WORKPRODUCTS / "cl13_operation.yaml")["mitigation"]["levels"]
    decision, confirm = float(20 * np.exp(0.3 * rng.standard_normal())), 5 * np.exp(0.5 * rng.standard_normal(FLEET["vehicles"]))
    allowed = float(next(v["within"] for v in levels if v["level"] == 1).split()[0])
    return {"result": "passed" if decision <= allowed and confirm.max() <= 60 else "failed", "label": "synthetic",
            "observed": {"alarm_to_decision_min": decision, "allowed_min": allowed, "slowest_vehicle_s": float(confirm.max()), "vehicles": FLEET["vehicles"]}}
