"""ctypes wrapper of the C kernel kernels.c (SPEC 5). SI units; rows are encounters.

`python3 -m rx1.kernels --build` compiles the library; otherwise it is built on first use.
The same seed gives the same result for any number of threads. Between CPUs, results agree only up to
rounding: the C maths library picks its exp, log, sin, cos, pow and erfc by processor.
"""
from __future__ import annotations

import ctypes as ct
import os
import pathlib
import subprocess
import sys
import tempfile

import numpy as np

from rx1.contracts import LINE, LINE_U, NFAC, NVAR, Injury, Kernel, LSParams, MCResult, VType

_SRC = pathlib.Path(__file__).with_name("kernels.c")
_SO = _SRC.parent / "_build" / "libkernels.so"
# -ffp-contract=off: the compiler does not fuse multiply and add, whatever -march=native offers
_CFLAGS = ["-O3", "-march=native", "-ffp-contract=off", "-fno-math-errno", "-fno-trapping-math", "-fPIC", "-shared", "-pthread",
           "-Wall", "-Wextra", "-Werror"]
_lib = None

# variables that are speeds, decelerations, distances or durations (SPEC 5: lo > 0), per kernel
_POSITIVE = {
    Kernel.CROSSING: (0, 1, 2, 3, 4, 5, 6, 7, 9),
    Kernel.REAR_END: (0, 1, 2, 3, 6, 9),
    Kernel.OBSTACLE: (0, 1, 3, 6, 7, 9),      # v_lead (2) may be 0: a stationary queue end
    Kernel.LATERAL: (0, 1, 2, 3, 4, 9),
    Kernel.FALSE_START: (0, 1, 2, 7, 9),
}

_d10, _d8 = ct.c_double * NVAR, ct.c_double * NFAC


class _Params(ct.Structure):
    _fields_ = [("kernel", ct.c_int32), ("injury", ct.c_int32), ("vtype", ct.c_int32 * NVAR),
                ("p1", _d10), ("p2", _d10), ("lo", _d10), ("hi", _d10), ("chol", _d10 * NVAR),
                ("p_on", _d8), ("p_off", _d8), ("parent", ct.c_int32 * NFAC), ("mult", _d10 * NFAC),
                ("cap", ct.c_double), ("cap_f", _d8), ("p_cap", _d8),
                ("beta", ct.c_double), ("L_e", ct.c_double), ("L_p", ct.c_double), ("hb_event", ct.c_int32),
                ("line_table", ct.c_void_p)]


class _Sums(ct.Structure):
    _fields_ = [("n_hb", ct.c_int64), ("n_coll", ct.c_int64),
                ("sum_serious", ct.c_double), ("sum_fatal", ct.c_double),
                ("sum_serious2", ct.c_double), ("sum_fatal2", ct.c_double),
                ("k_serious", ct.c_int64), ("k_fatal", ct.c_int64), ("n_over", ct.c_int64)]


def build(force: bool = False) -> pathlib.Path:
    """Compile kernels.c if the library is missing or older than the source."""
    if force or not _SO.exists() or _SO.stat().st_mtime < _SRC.stat().st_mtime:
        _SO.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix=".so", dir=_SO.parent)
        os.close(fd)
        try:
            subprocess.run(["gcc", *_CFLAGS, str(_SRC), "-o", tmp, "-lm"], check=True)
            os.replace(tmp, _SO)       # atomic: parallel processes never load a half-written file
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    return _SO


def _load() -> ct.CDLL:
    global _lib
    if _lib is None:
        lib = ct.CDLL(str(build()))
        P, V, i64 = ct.POINTER(_Params), ct.c_void_p, ct.c_int64
        lib.rx1_run_mc.argtypes = [P, i64, ct.c_uint64, ct.c_int, ct.c_double, ct.c_double, ct.POINTER(_Sums)]
        lib.rx1_injury_sup.argtypes = [P, ct.POINTER(ct.c_double), ct.POINTER(ct.c_double)]
        lib.rx1_injury_sup.restype = None
        lib.rx1_eval_x.argtypes = [P, i64] + [V] * 7
        lib.rx1_eval_x.restype = None
        lib.rx1_transform.argtypes = [P, i64] + [V] * 4
        lib.rx1_transform.restype = None
        lib.rx1_sample.argtypes = [P, i64, ct.c_uint64] + [V] * 3
        lib.rx1_sample.restype = None
        lib.rx1_line_integral.argtypes = [P, i64, V, V, V, ct.c_int, V, V, V, ct.c_double, ct.c_int, V, V, V, V]
        lib.rx1_stream_state.argtypes = [ct.c_uint64, ct.c_uint64, ct.c_int, V]
        lib.rx1_stream_state.restype = None
        _lib = lib
    return _lib


def _require(ok, what: str) -> None:
    if not ok:
        raise ValueError(what)


def _arr(a, shape, name: str, dtype=np.float64) -> np.ndarray:
    out = np.ascontiguousarray(a, dtype=dtype)
    _require(out.shape == shape, f"{name}: shape {out.shape}, expected {shape}")
    return out


def _params(p: LSParams) -> _Params:
    """Validate an LSParams block and copy it into the C struct."""
    s = _Params()
    kernel, s.injury = Kernel(p.kernel), Injury(p.injury)
    s.kernel = kernel
    vectors = {name: _arr(getattr(p, name), (NVAR,), name) for name in ("p1", "p2", "lo", "hi")}
    factors = {name: _arr(getattr(p, name), (NFAC,), name) for name in ("p_on", "p_off", "p_cap", "cap_f")}
    vtype = _arr(p.vtype, (NVAR,), "vtype", np.int32)
    parent = _arr(p.parent, (NFAC,), "parent", np.int32)
    chol = _arr(p.chol, (NVAR, NVAR), "chol")
    mult = _arr(p.mult, (NFAC, NVAR), "mult")
    lo, hi = vectors["lo"], vectors["hi"]
    _require(np.isin(vtype, [int(v) for v in VType]).all(), "vtype: unknown type")
    _require(np.isfinite(vectors["p1"]).all() and np.isfinite(vectors["p2"]).all(), "p1, p2: not finite")
    _require(np.all(lo <= hi), "lo, hi: need lo <= hi, no NaN")
    for i in _POSITIVE[kernel]:
        _require(lo[i] > 0, f"lo[{i}]: must be > 0 for kernel {kernel.name}")
    if kernel == Kernel.OBSTACLE:
        _require(lo[2] >= 0, "lo[2]: lead speed must be >= 0")
    if kernel == Kernel.REAR_END:
        _require(lo[2] >= 4, "lo[2]: HB-2 is a deceleration above 4 m/s^2, so lo must be >= 4")
    if kernel != Kernel.CROSSING:       # in K1 variable 5 is a distance, not a presence score
        _require(not (lo[5] == 0 and hi[5] == 0), "x5: a constant 0 is neither present nor absent")
    _require(np.isfinite(chol).all() and not np.triu(chol, 1).any(), "chol: must be finite and lower triangular")
    _require(np.array_equal(chol[LINE], np.eye(NVAR)[LINE]), "chol: row 9 must be the unit vector")
    for name in ("p_on", "p_off", "p_cap"):
        _require(np.all((factors[name] >= 0) & (factors[name] <= 1)), f"{name}: not a probability")
    _require(np.all((parent >= -1) & (parent < np.arange(NFAC))), "parent: index must be < own index, or -1")
    _require(np.isfinite(mult).all(), "mult: not finite")
    _require(p.cap > 0 and np.all(factors["cap_f"] > 0), "cap, cap_f: must be > 0")
    _require(np.isfinite(p.beta), "beta: not finite")
    _require(np.isfinite(p.L_e) and p.L_e >= 0, "L_e: must be >= 0")
    _require(np.isfinite(p.L_p) and p.L_p >= 0, "L_p: must be >= 0")
    for name, a in (*vectors.items(), *factors.items()):
        getattr(s, name)[:] = a.tolist()
    s.vtype[:] = vtype.tolist()
    s.parent[:] = parent.tolist()
    for i in range(NVAR):
        s.chol[i][:] = chol[i].tolist()
    for f in range(NFAC):
        s.mult[f][:] = mult[f].tolist()
    s.cap, s.beta, s.L_e, s.L_p, s.hb_event = p.cap, p.beta, p.L_e, p.L_p, bool(p.hb_event)
    if p.line_table is not None:
        table = _arr(p.line_table, LINE_U.shape, "line_table").copy()
        _require(np.isfinite(table).all() and np.all(np.diff(table) >= 0), "line_table: finite, non-decreasing")
        s.table = table                 # keeps the memory alive as long as the struct
        s.line_table = table.ctypes.data
    return s


def _count(n) -> int:
    _require(n >= 0 and int(n) == n, "n: must be a non-negative integer")
    return int(n)


def _seed(seed) -> int:
    _require(0 <= seed < 2**64, "seed: must be in [0, 2**64)")
    return int(seed)


def _rows(U, F, C):
    U = np.ascontiguousarray(U, dtype=np.float64)
    _require(U.ndim == 2 and U.shape[1] == NVAR, f"U: shape {U.shape}, expected (n, {NVAR})")
    _require(np.isfinite(U).all(), "U: not finite")
    n = len(U)
    return U, _arr(F, (n, NFAC), "F", np.bool_), _arr(C, (n, NFAC), "C", np.bool_)


def _eval(s: _Params, X: np.ndarray) -> dict:
    n = len(X)
    out = {"g": np.empty(n), "hb": np.empty(n, bool), "coll": np.empty(n, bool),
           "v_imp": np.empty(n), "p_serious": np.empty(n), "p_fatal": np.empty(n)}
    _load().rx1_eval_x(ct.byref(s), n, X.ctypes.data, *(a.ctypes.data for a in out.values()))
    return out


def eval_x(p: LSParams, X) -> dict:
    """Kernel and injury on final variables X [n, NVAR]: no caps, beta or clip. v_imp in m/s."""
    X = np.ascontiguousarray(X, dtype=np.float64)
    _require(X.ndim == 2 and X.shape[1] == NVAR, f"X: shape {X.shape}, expected (n, {NVAR})")
    _require(not np.isnan(X).any(), "X: contains NaN")
    return _eval(_params(p), X)


def eval_u(p: LSParams, U, F, C) -> dict:
    """Standard normals U, factors F and recognitions C -> outcomes, with the final variables as 'x'."""
    s = _params(p)
    U, F, C = _rows(U, F, C)
    X = np.empty_like(U)
    _load().rx1_transform(ct.byref(s), len(U), U.ctypes.data, F.ctypes.data, C.ctypes.data, X.ctypes.data)
    out = _eval(s, X)
    out["x"] = X
    return out


def sample(p: LSParams, n: int, seed: int):
    """n draws of (U [n, NVAR] normals, F [n, NFAC], C [n, NFAC]); its stream differs from run_mc's."""
    s, n = _params(p), _count(n)
    U, F, C = np.empty((n, NVAR)), np.empty((n, NFAC), bool), np.empty((n, NFAC), bool)
    _load().rx1_sample(ct.byref(s), n, _seed(seed), U.ctypes.data, F.ctypes.data, C.ctypes.data)
    return U, F, C


def _sup(s: _Params) -> tuple[float, float]:
    b_s, b_f = ct.c_double(), ct.c_double()
    _load().rx1_injury_sup(ct.byref(s), ct.byref(b_s), ct.byref(b_f))
    return b_s.value, b_f.value


def injury_sup(p: LSParams) -> tuple[float, float]:
    """Upper limits of (p_serious, p_fatal) on the clipped box; derivation at rx1_injury_sup in kernels.c."""
    return _sup(_params(p))


def run_mc(p: LSParams, n: int, seed: int, threads: int = 2) -> MCResult:
    """Sums over n encounters; one random stream per 65536, so `threads` does not change the result."""
    s, n = _params(p), _count(n)
    _require(threads >= 1, "threads: must be >= 1")
    b_s, b_f = _sup(s)
    t = _Sums()
    if _load().rx1_run_mc(ct.byref(s), n, _seed(seed), threads, b_s, b_f, ct.byref(t)):
        raise MemoryError("run_mc")
    if t.n_over:
        raise RuntimeError(f"injury_sup is not an upper limit in {t.n_over} runs")
    return MCResult(n=n, n_hb=t.n_hb, n_coll=t.n_coll, sum_serious=t.sum_serious, sum_fatal=t.sum_fatal,
                    sum_serious2=t.sum_serious2, sum_fatal2=t.sum_fatal2,
                    k_serious=t.k_serious, k_fatal=t.k_fatal, b_serious=b_s, b_fatal=b_f)


def _stream_state(seed: int, block: int, is_sample: bool = False) -> tuple[int, ...]:
    """First generator state of the stream of (seed, block) in run_mc or sample; for the tests."""
    state = (ct.c_uint64 * 4)()
    _load().rx1_stream_state(_seed(seed), block, is_sample, state)
    return tuple(state)


def line_integral(p: LSParams, U, F, C, grid: int = 801, umax: float = 9.0, threads: int = 2,
                  offset=None) -> dict:
    """Per row, the expectation over u ~ N(0, 1) of variable 9 of hb, coll, p_serious, p_fatal.

    Trapezoid rule on `grid` points in [-umax, umax], weights normalised to sum 1; U[:, 9] is ignored.
    A jump of the integrand costs at most about half a grid step times the normal density there. With
    `offset` (one value in [0, 1) per row) the inner nodes of row i move up by offset[i] grid steps; for
    offsets drawn uniformly the error then has mean zero.
    """
    s = _params(p)
    U, F, C = _rows(U, F, C)
    _require(grid >= 2 and umax > 0 and threads >= 1, "need grid >= 2, umax > 0, threads >= 1")
    u = np.linspace(-umax, umax, grid)
    w = np.exp(-0.5 * u * u)
    w[[0, -1]] *= 0.5
    w /= w.sum()
    shift = None
    if offset is not None:
        offset = _arr(offset, (len(U),), "offset")
        _require(np.all((offset >= 0) & (offset < 1)), "offset: must be in [0, 1)")
        shift = offset.ctypes.data
    out = {k: np.empty(len(U)) for k in ("hb", "coll", "p_serious", "p_fatal")}
    if _load().rx1_line_integral(ct.byref(s), len(U), U.ctypes.data, F.ctypes.data, C.ctypes.data, grid,
                                 u.ctypes.data, w.ctypes.data, shift, umax, threads, *(a.ctypes.data for a in out.values())):
        raise MemoryError("line_integral")
    return out


if __name__ == "__main__":
    if sys.argv[1:] != ["--build"]:
        sys.exit("usage: python3 -m rx1.kernels --build")
    print(build(force=True))
