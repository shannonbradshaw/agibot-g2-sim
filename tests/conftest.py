import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pathlib

import pytest

ASSETS = pathlib.Path(os.environ.get("G2_ASSETS_DIR", pathlib.Path(__file__).parent.parent / "assets"))


@pytest.fixture(scope="session")
def assets_dir():
    """The folder scripts/fetch_assets.py fills. Tests that need it skip without it."""
    if not (ASSETS / "G2_crsB_omnipicker" / "robot.usda").exists():
        pytest.skip(f"no fetched assets in {ASSETS}; run scripts/fetch_assets.py")
    return ASSETS
