#!/usr/bin/env python3
"""Record measurements from a live machine into evidence/live/<run id>/.

    python scripts/live_evidence.py setup pose lidar imu link-base

Each word is one measurement; each writes one file. Uses the same environment
variables as the live tests (G2_MACHINE_ADDRESS, G2_API_KEY_ID, G2_API_KEY, and
optionally G2_PART_ID and G2_RUN_ID). `pose` resets the world; `link-base` drives
the base 0.5 m and turns it 90 degrees.
"""

import asyncio
import datetime
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from g2sim import live  # noqa: E402


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _chassis(robot) -> dict:
    from viam.components.movement_sensor import MovementSensor

    readings = await MovementSensor.from_robot(robot, "imu").get_readings()
    position = readings["sim_position_m"]
    return {
        "sim_time_s": round(readings["sim_time_s"], 3),
        "x_m": round(position["x"], 4),
        "y_m": round(position["y"], 4),
        "z_m": round(position["z"], 4),
        "roll_deg": round(readings["roll_deg"], 2),
        "pitch_deg": round(readings["pitch_deg"], 2),
        "yaw_deg": round(readings["yaw_deg"], 2),
    }


async def setup(robot) -> dict:
    from viam.components.generic import Generic

    status = await Generic.from_robot(robot, "world").do_command({"command": "status"})
    return {
        "lines": await live.describe_setup(),
        "resources": sorted(f"{n.subtype}/{n.name}" for n in robot.resource_names),
        "world_status": {k: status.get(k) for k in ("booted", "playing", "error", "mock", "settings")},
    }


async def pose(robot) -> dict:
    """The chassis before a reset, then eight samples after one."""
    from viam.components.generic import Generic

    world = Generic.from_robot(robot, "world")
    before = await _chassis(robot)
    reset = await world.do_command({"command": "reset"})
    samples = []
    for _ in range(8):
        samples.append(await _chassis(robot))
        await asyncio.sleep(0.25)
    return {"before_reset": before, "reset_reply": dict(reset), "after_reset": samples}


async def lidar(robot) -> dict:
    from viam.components.camera import Camera

    camera = Camera.from_robot(robot, "lidar")
    scans = []
    for _ in range(6):
        cloud, mime = await camera.get_point_cloud()
        header = cloud[:400].decode("ascii", errors="replace")
        scans.append({"mime": mime, "bytes": len(cloud), "points": int(header.split("POINTS")[1].split()[0])})
        await asyncio.sleep(1.0)
    return {"scans": scans}


async def imu(robot) -> dict:
    from viam.components.movement_sensor import MovementSensor

    sensor = MovementSensor.from_robot(robot, "imu")
    acceleration = await sensor.get_linear_acceleration()
    readings = await sensor.get_readings()
    return {
        "linear_acceleration_m_s2": [round(v, 3) for v in (acceleration.x, acceleration.y, acceleration.z)],
        "reading_keys": sorted(readings),
        "chassis": await _chassis(robot),
    }


async def link_base(robot) -> dict:
    """Each arm's end position and kinematics, before and after the base drives."""
    from viam.components.arm import Arm
    from viam.components.base import Base

    async def arms() -> dict:
        out = {}
        for name in ("torso", "head", "left-arm", "right-arm"):
            arm = Arm.from_robot(robot, name)
            end = await arm.get_end_position()
            try:
                reply = await arm.get_kinematics()  # (format, data, and in newer SDKs meshes)
                kinematics = f"served: format {reply[0]}, {len(reply[1])} bytes"
            except Exception as exc:
                kinematics = f"error: {str(exc)[:160]}"
            out[name] = {"end_mm": [round(end.x), round(end.y), round(end.z)], "kinematics": kinematics}
        return out

    result = {"before": {"chassis": await _chassis(robot), "arms": await arms()}}
    base = Base.from_robot(robot, "base")
    await base.move_straight(distance=500, velocity=200)
    await base.spin(angle=90, velocity=45)
    result["after_500_mm_and_90_deg"] = {"chassis": await _chassis(robot), "arms": await arms()}
    return result


MEASUREMENTS = {"setup": setup, "pose": pose, "lidar": lidar, "imu": imu, "link-base": link_base}


async def main(names: list[str]) -> int:
    unknown = [n for n in names if n not in MEASUREMENTS]
    if unknown or not names:
        print(f"choose from {sorted(MEASUREMENTS)}", file=sys.stderr)
        return 2
    folder = live.EVIDENCE / live.run_id()
    folder.mkdir(parents=True, exist_ok=True)
    robot = await live.connect()
    try:
        for name in names:
            started = _now()
            result = await MEASUREMENTS[name](robot)
            path = folder / f"{name}.json"
            path.write_text(json.dumps({"run_id": live.run_id(), "measured_at": started, **result}, indent=1) + "\n")
            print(f"wrote {path.relative_to(live.EVIDENCE.parent.parent)}")
    finally:
        await robot.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
