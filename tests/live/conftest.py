"""Live tests: a running machine built from fragment/agibot-g2-isaac.json.

Set G2_MACHINE_ADDRESS, G2_API_KEY_ID and G2_API_KEY (a key for that machine).
Without them every test here is skipped. Nothing here creates or deletes
anything in a Viam organization; the tests only move the simulated robot.
"""

import os

import pytest
import pytest_asyncio

NEEDED = ("G2_MACHINE_ADDRESS", "G2_API_KEY_ID", "G2_API_KEY")


def pytest_collection_modifyitems(config, items):
    missing = [name for name in NEEDED if not os.environ.get(name)]
    for item in items:
        if "tests/live" in str(item.fspath).replace(os.sep, "/"):
            item.add_marker(pytest.mark.live)
            if missing:
                item.add_marker(pytest.mark.skip(reason=f"live test: set {', '.join(missing)}"))


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def robot():
    # The SDK builds a client only for component types that are imported before it connects.
    import viam.components.arm  # noqa: F401
    import viam.components.base  # noqa: F401
    import viam.components.camera  # noqa: F401
    import viam.components.generic  # noqa: F401
    import viam.components.gripper  # noqa: F401
    import viam.components.movement_sensor  # noqa: F401
    from viam.robot.client import RobotClient

    options = RobotClient.Options.with_api_key(
        api_key=os.environ["G2_API_KEY"], api_key_id=os.environ["G2_API_KEY_ID"]
    )
    client = await RobotClient.at_address(os.environ["G2_MACHINE_ADDRESS"], options)
    yield client
    await client.close()
