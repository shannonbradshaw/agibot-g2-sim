"""The G2 on a running Isaac Sim machine: every component answers and moves."""

import asyncio
import math
import time

import pytest

pytestmark = pytest.mark.asyncio(loop_scope="session")

ARM_TOLERANCE_DEG = 1.5
COMPONENTS = [
    "world", "torso", "head", "left-arm", "right-arm", "left-gripper", "right-gripper",
    "base", "head-cam", "left-wrist-cam", "right-wrist-cam", "lidar", "imu", "overview-cam",
]
# small moves inside every joint limit of the crsB variant, away from the zero pose
TARGETS_DEG = {
    "left-arm": [20, -15, 10, -30, 15, 10, -20],
    "right-arm": [-20, 15, -10, -30, -15, -10, 20],
    "torso": [-10, 20, -10, 5, 15],
    "head": [20, 5, 10],
}


async def _move_and_read(robot, name, target):
    from viam.components.arm import Arm
    from viam.proto.component.arm import JointPositions

    arm = Arm.from_robot(robot, name)
    await arm.move_to_joint_positions(JointPositions(values=target))
    return list((await arm.get_joint_positions()).values)


async def _sim_position(robot):
    from viam.components.movement_sensor import MovementSensor

    readings = await MovementSensor.from_robot(robot, "imu").get_readings()
    position = readings["sim_position_m"]
    return (position["x"], position["y"], position["z"]), float(readings["yaw_deg"])


async def test_robot_stands_on_its_wheels_where_it_was_placed_after_a_reset(robot):
    # Found live on 2026-12-06: the robot did not start where it was placed (in one run the
    # chassis was 0.94 m under the floor after a reset), and 13 of the 16 other tests still
    # passed. A reset puts a correctly loaded robot back at the spawn pose.
    from viam.components.generic import Generic
    from viam.components.movement_sensor import MovementSensor

    assert (await Generic.from_robot(robot, "world").do_command({"command": "reset"}))["ok"] is True
    imu = MovementSensor.from_robot(robot, "imu")
    for _ in range(6):
        readings = await imu.get_readings()
        position = readings["sim_position_m"]
        assert (position["x"], position["y"]) == pytest.approx((0.0, 0.0), abs=0.03)
        assert position["z"] == pytest.approx(0.04, abs=0.01)  # base_link, wheels on the ground
        assert readings["roll_deg"] == pytest.approx(0.0, abs=2.0)
        assert readings["pitch_deg"] == pytest.approx(0.0, abs=2.0)
        await asyncio.sleep(0.5)


async def test_boot_to_ready_with_every_component(robot):
    from viam.components.generic import Generic

    names = {resource.name for resource in robot.resource_names}
    assert set(COMPONENTS) <= names
    status = await Generic.from_robot(robot, "world").do_command({"command": "status"})
    assert status["booted"] is True and status["error"] == ""
    assert status["playing"] is True


@pytest.mark.parametrize("name", ["left-arm", "right-arm", "torso", "head"])
async def test_limb_moves_to_a_joint_target_and_reports_it(robot, name):
    target = TARGETS_DEG[name]
    reached = await _move_and_read(robot, name, target)
    assert len(reached) == len(target)
    assert reached == pytest.approx(target, abs=ARM_TOLERANCE_DEG)
    home = await _move_and_read(robot, name, [0.0] * len(target))
    assert home == pytest.approx([0.0] * len(target), abs=ARM_TOLERANCE_DEG)


@pytest.mark.parametrize("name", ["left-arm", "right-arm"])
async def test_arm_reports_an_end_pose(robot, name):
    from viam.components.arm import Arm

    pose = await Arm.from_robot(robot, name).get_end_position()
    assert all(math.isfinite(v) for v in (pose.x, pose.y, pose.z))
    # at the zero pose the hand is an arm's length (about 0.7 m) from the shoulder mount
    assert 400 < math.dist((pose.x, pose.y, pose.z), (0, 0, 0)) < 1100


@pytest.mark.parametrize("name", ["left-gripper", "right-gripper"])
async def test_gripper_opens_and_closes(robot, name):
    from viam.components.gripper import Gripper

    gripper = Gripper.from_robot(robot, name)
    await gripper.open()
    await asyncio.sleep(1.0)
    opened = (await gripper.is_holding_something()).meta
    await gripper.grab()
    await asyncio.sleep(1.0)
    closed = (await gripper.is_holding_something()).meta
    await gripper.open()
    assert opened["jaw_deg"] == pytest.approx(opened["open_deg"], abs=3.0)
    assert closed["jaw_deg"] == pytest.approx(closed["closed_deg"], abs=3.0)
    assert abs(opened["jaw_deg"] - closed["jaw_deg"]) > 35.0


async def test_base_drives_forward_then_turns(robot):
    from viam.components.base import Base

    base = Base.from_robot(robot, "base")
    start, start_yaw = await _sim_position(robot)
    await base.move_straight(distance=500, velocity=200)
    after, yaw = await _sim_position(robot)
    assert math.dist(start[:2], after[:2]) == pytest.approx(0.5, abs=0.1)
    # +x of the robot file is forward
    heading = math.radians(start_yaw)
    forward = (after[0] - start[0]) * math.cos(heading) + (after[1] - start[1]) * math.sin(heading)
    assert forward > 0.35
    await base.spin(angle=90, velocity=45)
    _, turned = await _sim_position(robot)
    assert (turned - yaw + 180) % 360 - 180 == pytest.approx(90, abs=10)
    assert after[2] == pytest.approx(start[2], abs=0.02)  # still on its wheels


@pytest.mark.parametrize(
    "name,sources",
    [("head-cam", {"color", "depth"}), ("left-wrist-cam", None), ("right-wrist-cam", None), ("overview-cam", None)],
)
async def test_camera_returns_a_real_image(robot, evidence_dir, name, sources):
    import io

    from PIL import Image
    from viam.components.camera import Camera

    images, _ = await Camera.from_robot(robot, name).get_images()
    assert images
    if sources:
        assert {image.name for image in images} == sources
    color = next(i for i in images if i.name != "depth")
    assert len(color.data) > 1000
    picture = Image.open(io.BytesIO(color.data)).convert("RGB")
    assert picture.size[0] >= 320
    low, high = picture.convert("L").getextrema()
    assert high - low > 10, "a flat image: the camera is not seeing the scene"
    picture.save(evidence_dir / f"{name}.png")
    if sources:
        depth = next(i for i in images if i.name == "depth")
        assert len(depth.data) > 1000
        (evidence_dir / f"{name}.depth.dep").write_bytes(depth.data)


async def test_lidar_returns_points(robot):
    from viam.components.camera import Camera

    lidar = Camera.from_robot(robot, "lidar")
    points = 0
    for _ in range(10):  # the first scan after a start or reset is empty until one rotation completes
        cloud, mime = await lidar.get_point_cloud()
        assert "pcd" in mime
        header = cloud[:400].decode("ascii", errors="replace")
        points = int(header.split("POINTS")[1].split()[0])
        if points:
            break
        await asyncio.sleep(1.0)
    assert points > 100


async def test_imu_returns_readings(robot):
    from viam.components.movement_sensor import MovementSensor

    imu = MovementSensor.from_robot(robot, "imu")
    readings = await imu.get_readings()
    assert {"sim_position_m", "yaw_deg", "speed_mps"} <= set(readings)
    acceleration = await imu.get_linear_acceleration()
    assert acceleration.z == pytest.approx(9.81, abs=1.0)  # at rest it reads gravity


async def test_both_arms_move_while_the_base_drives(robot):
    from viam.components.base import Base
    from viam.proto.common import Vector3

    base = Base.from_robot(robot, "base")
    start, _ = await _sim_position(robot)
    began = time.monotonic()
    await base.set_velocity(linear=Vector3(x=0, y=150, z=0), angular=Vector3(x=0, y=0, z=0))
    try:
        left, right = await asyncio.gather(
            _move_and_read(robot, "left-arm", TARGETS_DEG["left-arm"]),
            _move_and_read(robot, "right-arm", TARGETS_DEG["right-arm"]),
        )
        still_driving = await base.is_moving()
        during, _ = await _sim_position(robot)
    finally:
        await base.stop()
    elapsed = time.monotonic() - began
    assert left == pytest.approx(TARGETS_DEG["left-arm"], abs=ARM_TOLERANCE_DEG)
    assert right == pytest.approx(TARGETS_DEG["right-arm"], abs=ARM_TOLERANCE_DEG)
    assert still_driving
    assert math.dist(start[:2], during[:2]) > 0.05, f"base did not move in {elapsed:.1f}s"
    await asyncio.gather(
        _move_and_read(robot, "left-arm", [0.0] * 7), _move_and_read(robot, "right-arm", [0.0] * 7)
    )
