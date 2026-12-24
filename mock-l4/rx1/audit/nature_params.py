"""Loads the world file and builds nature's parameter blocks (ruling R-03). For the audit and rx1/nature.py only.

World file (YAML path or dict):
    id: str
    ls:
      LS-01:
        set: <numbers as in rx1/params/twin_prior.yaml, merged onto the twin prior; may be partial>
        hidden: {5: {key: str, text: what a reviewer would write, parent: listed factor or null, p_on, p_off, mult: {i: m},
                     p_novelty: P(novelty monitor recognises it), p_found: P(recognised once it is listed)}}
A scenario that is missing in the file is identical to the twin prior.
"""
from __future__ import annotations

import pathlib
from dataclasses import replace

from rx1 import twin, world as definitions
from rx1.contracts import NFAC, LSParams
from rx1.world import known, merge, require

NATURE = pathlib.Path(__file__).resolve().with_name("world") / "nature.yaml"
HIDDEN_KEYS = {"key", "text", "parent", "p_on", "p_off", "mult", "p_novelty", "p_found"}


def load_world(world=None) -> dict:
    """{'id': str, 'ls': {LS: {'set': numbers, 'hidden': {index: condition}}}}; None = the real world of RX-1."""
    if not isinstance(world, dict):
        path = NATURE if world is None else pathlib.Path(world)
        if not path.exists():
            raise FileNotFoundError(f"world file {path} does not exist")
        world = definitions.read_yaml(path)
    known(world, {"id", "ls"}, "world")
    require(isinstance(world.get("id"), str), "world: needs an id")
    ls_defs = definitions.load_ls()
    known(world.get("ls"), set(ls_defs), "world ls")
    out = {"id": world["id"], "ls": {}}
    for ls, d in ls_defs.items():
        entry = world["ls"].get(ls) or {}
        known(entry, {"set", "hidden"}, f"world {ls}")
        hidden = entry.get("hidden") or {}
        for i, h in hidden.items():
            _check_hidden(ls, d, i, h)
        keys = [h["key"] for h in hidden.values()]
        require(len(set(keys)) == len(keys), f"world {ls}: two hidden conditions with the same key")
        out["ls"][ls] = {"set": entry.get("set") or {}, "hidden": hidden}
    return out


def _check_hidden(ls: str, ls_def: dict, i, h: dict) -> None:
    where = f"world {ls} hidden {i!r}"
    definitions.with_factor(ls_def, i, "check")       # raises if the index is not free
    known(h, HIDDEN_KEYS, where)
    require(HIDDEN_KEYS - {"parent", "p_off"} <= set(h), f"{where}: needs {sorted(HIDDEN_KEYS)}")
    parent = h.get("parent")
    require(parent is None or (parent in range(NFAC) and ls_def["factors"][parent]["name"] != definitions.RESERVED),
            f"{where}: the parent must be a listed factor of the work product")
    for k in ("p_novelty", "p_found"):
        definitions.probability(h[k], f"{where} {k}")


def _numbers(ls: str, world: dict) -> dict:
    return merge(twin.prior(ls), world["ls"][ls]["set"])


def _positions(release: str, ls_def: dict, hidden: dict) -> tuple[dict, set]:
    """({factor index: condition}, indices that findings.yaml lists in this release).

    A listed condition sits at the index that findings.yaml gives it, so that the logs and the twin agree. The others keep
    their index, or move to a free one. A finding that this world does not contain never occurs here."""
    ls = ls_def["id"]
    index = {e["key"]: e["index"] for e in definitions.findings(release, ls)}
    placed = {index[h["key"]]: h for h in hidden.values() if h["key"] in index}
    listed = set(placed)
    free = [i for i in reversed(range(NFAC)) if i not in index.values() and ls_def["factors"][i]["name"] == definitions.RESERVED]
    rest = {i: h for i, h in hidden.items() if h["key"] not in index}
    for i, h in rest.items():
        spot = i if i in free else next((j for j in free if j not in rest), None)
        require(spot is not None, f"world {ls}: no free factor index for '{h['key']}'")
        free.remove(spot)
        placed[spot] = h
    return placed, listed


def nature_params(release: str, ls: str, world=None) -> LSParams:
    """Nature's block. `hidden` = indices of the conditions that the findings of the release do not list.

    An unlisted condition is met by novelty_cap with probability p_novelty, a listed one by finding_measure with p_found,
    each only in releases and scenarios that have the measure (releases.yaml)."""
    w = load_world(world)
    ls_def, numbers = definitions.load_ls()[ls], _numbers(ls, w)
    policy = definitions.speed_policy(release, ls)
    novelty_cap = policy.get("novelty_cap")
    placed, listed = _positions(release, ls_def, w["ls"][ls]["hidden"])
    for i, h in placed.items():
        ls_def = definitions.with_factor(ls_def, i, h["key"])
        numbers["factors"][i] = {k: h[k] for k in ("parent", "p_on", "p_off", "mult") if k in h}
        if i in listed:
            policy = twin.finding_policy(policy, i, h["p_found"])
        elif novelty_cap is not None:
            policy = definitions.with_cap(policy, i, novelty_cap, h["p_novelty"])
    p = definitions.build(ls_def, release, numbers, policy)
    return replace(p, hidden=tuple(sorted(set(placed) - listed)))


def nature_rates(release: str, world=None) -> dict[str, float]:
    """Encounters or HB events per hour of every LS. LS-05 and LS-06 share the rate of HB-2."""
    w = load_world(world)
    lam = {ls: definitions.rate(_numbers(ls, w), release) for ls in w["ls"]}
    require(lam["LS-05"] == lam["LS-06"], "world: LS-05 and LS-06 share the rate of HB-2")
    return lam


def cluster(ls: str, world=None) -> float:
    """Shape of the Gamma multiplier per drive (mean 1); inf = pure Poisson."""
    w = load_world(world)
    k = {s: definitions.cluster(_numbers(s, w)) for s in {ls, "LS-05", "LS-06"}}
    require(k["LS-05"] == k["LS-06"], "world: LS-05 and LS-06 share the clustering of HB-2")
    return k[ls]


def review_texts(ls: str, world=None) -> dict[str, str]:
    """{key of a hidden condition: what a reviewer would write}."""
    return {h["key"]: h["text"] for h in load_world(world)["ls"][ls]["hidden"].values()}
