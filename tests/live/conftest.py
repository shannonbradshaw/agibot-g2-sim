"""Live tests: a running machine built from fragment/agibot-g2-isaac.json.

Set G2_MACHINE_ADDRESS, G2_API_KEY_ID and G2_API_KEY (a key for that machine).
Without them every test here is skipped. Nothing here creates or deletes
anything in a Viam organization; the tests only move the simulated robot.

Optional: G2_PART_ID makes the report header show the machine's saved config
(modules with versions, fragment ids). G2_RUN_ID names the folder under
evidence/live/ that images go to (default: the UTC start time).
"""

import os

import pytest
import pytest_asyncio

from g2sim import live

NEEDED = ("G2_MACHINE_ADDRESS", "G2_API_KEY_ID", "G2_API_KEY")
RUN_ID = live.run_id()


def pytest_report_header(config):
    if any(not os.environ.get(name) for name in NEEDED):
        return None
    lines = [f"g2 run id: {RUN_ID}", f"g2 machine: {os.environ['G2_MACHINE_ADDRESS']}"]
    try:
        lines += live.describe_setup_sync()
    except Exception as exc:  # the header must never stop a run
        lines.append(f"g2 setup: could not read it ({type(exc).__name__}: {str(exc)[:120]})")
    return lines


def pytest_collection_modifyitems(config, items):
    missing = [name for name in NEEDED if not os.environ.get(name)]
    for item in items:
        if "tests/live" in str(item.fspath).replace(os.sep, "/"):
            item.add_marker(pytest.mark.live)
            if missing:
                item.add_marker(pytest.mark.skip(reason=f"live test: set {', '.join(missing)}"))


@pytest.fixture(scope="session")
def evidence_dir():
    path = live.EVIDENCE / RUN_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def robot():
    client = await live.connect()
    yield client
    await client.close()
