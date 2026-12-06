"""Helpers for runs against a live machine: connect, describe the setup, name the run.

Needs viam-sdk. Reads G2_MACHINE_ADDRESS, G2_API_KEY_ID, G2_API_KEY, and optionally
G2_PART_ID and G2_RUN_ID. Never prints a key.
"""

from __future__ import annotations

import asyncio
import datetime
import hashlib
import json
import os
import pathlib
from typing import Any

EVIDENCE = pathlib.Path(__file__).parent.parent / "evidence" / "live"
_STARTED = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def run_id() -> str:
    return os.environ.get("G2_RUN_ID") or _STARTED


def setup_lines(part_config: dict[str, Any], fragments: dict[str, dict[str, Any]]) -> list[str]:
    """What a machine is running, from its saved config and the fragments it names.
    `fragments` maps a fragment id to {"name": ..., "config": ...} for those that could be read."""
    canonical = json.dumps(part_config, sort_keys=True).encode()
    lines = [f"g2 config sha256: {hashlib.sha256(canonical).hexdigest()}"]

    def modules(config: dict[str, Any], where: str) -> None:
        for module in config.get("modules", []):
            if module.get("type") == "registry":
                lines.append(f"g2 module ({where}): {module['module_id']} version {module.get('version')}")
            else:
                lines.append(f"g2 module ({where}): local {module.get('executable_path')}")
        usd = [
            c["attributes"]["usd_path"]
            for c in config.get("components", [])
            if "usd_path" in c.get("attributes", {})
        ]
        for path in usd:
            lines.append(f"g2 usd_path ({where}): {path}")

    modules(part_config, "machine config")
    for entry in part_config.get("fragments", []):
        fragment_id = entry["id"] if isinstance(entry, dict) else entry
        found = fragments.get(fragment_id)
        if found is None:
            lines.append(f"g2 fragment: {fragment_id} (could not read it)")
            continue
        lines.append(f"g2 fragment: {fragment_id} name {found['name']}")
        modules(found["config"], f"fragment {found['name']}")
    if not part_config.get("fragments"):
        lines.append("g2 fragment: none (components are in the machine config)")
    return lines


async def connect():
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
    return await RobotClient.at_address(os.environ["G2_MACHINE_ADDRESS"], options)


async def describe_setup() -> list[str]:
    part_id = os.environ.get("G2_PART_ID")
    if not part_id:
        return ["g2 setup: set G2_PART_ID to record the machine's modules and fragment"]
    from viam.app.viam_client import ViamClient
    from viam.rpc.dial import DialOptions

    client = await ViamClient.create_from_dial_options(
        DialOptions.with_api_key(os.environ["G2_API_KEY"], os.environ["G2_API_KEY_ID"])
    )
    try:
        part = await client.app_client.get_robot_part(part_id)
        config = dict(part.robot_config or {})
        fragments = {}
        for entry in config.get("fragments", []):
            fragment_id = entry["id"] if isinstance(entry, dict) else entry
            try:
                fragment = await client.app_client.get_fragment(fragment_id)
                fragments[fragment_id] = {"name": fragment.name, "config": dict(fragment.fragment)}
            except Exception:
                pass
        return [f"g2 part: {part_id}", *setup_lines(config, fragments)]
    finally:
        client.close()


def describe_setup_sync() -> list[str]:
    return asyncio.run(describe_setup())
