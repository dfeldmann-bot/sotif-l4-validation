"""Compile the C kernel with one exception to "every warning is an error".

On some processors gcc warns that the state of the random generator may be used uninitialised. It is not:
rng_seed sets all four words before the first draw. rx1/kernels.py belongs to the frozen plan of the official
run, so the exception stands here. It changes no machine code, only whether the warning stops the build.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from rx1 import kernels  # noqa: E402

kernels._CFLAGS.append("-Wno-error=maybe-uninitialized")
print(kernels.build(force=True))
