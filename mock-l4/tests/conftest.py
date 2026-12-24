import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))


def pytest_addoption(parser):
    parser.addoption("--heavy", action="store_true", help="also run tests marked heavy")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--heavy"):
        return
    skip = pytest.mark.skip(reason="heavy; run with --heavy")
    for item in items:
        if "heavy" in item.keywords:
            item.add_marker(skip)
