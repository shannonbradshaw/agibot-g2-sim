"""Build the `agibot-g2-isaac` fragment from the listing of the G2 USD.

Joint names, link names and poses come from the listing, so they are AgiBot's,
unchanged. What this file decides is which Viam component gets which joints,
and the choices the USD does not make (lidar preset and mount, image sizes).
"""

from __future__ import annotations

import math
from typing import Any

from . import model as g2model

import dataclasses

PRIM = "/World/g2"
LOADER = "torso"
WORLD = "world"
ISAAC_MODULE_ID = "viam-labs:isaac-sim"
ISAAC_MODULE_VERSION = "0.0.7-rc4"
ASSET_MODULE_ID = "shannon:agibot-g2-sim"
ASSET_MODULE_NAME = "agibot-g2"
ASSET_MODULE_VERSION = "0.1.1"


@dataclasses.dataclass(frozen=True)
class IsaacModule:
    """Which build of the isaac-sim module a fragment runs, and the namespace:family its
    models are registered under."""

    module_id: str
    version: str
    model_prefix: str


UPSTREAM_ISAAC = IsaacModule(ISAAC_MODULE_ID, ISAAC_MODULE_VERSION, ISAAC_MODULE_ID)
# A private registry build of the fork branch with the link_base fix (upstream main at
# 1643680 plus fork commit 3e6b7ea; packaging commit 111bac5 on branch
# 76-linkbase-registry). The registry requires a module's declared models to be in its
# organization's namespace, so its models are shannon:isaac-sim:*.
LINKBASE_ISAAC = IsaacModule("shannon:isaac-sim-linkbase", "0.0.7-rc4.linkbase.1", "shannon:isaac-sim")
# fragment name -> the isaac-sim build it runs. Each is written to fragment/<name>.json.
VARIANTS = {
    "agibot-g2-isaac": UPSTREAM_ISAAC,
    "agibot-g2-isaac-linkbase": LINKBASE_ISAAC,
}

# viam-server unpacks a registry module into a package named m_<module name>
DEFAULT_ASSET_ROOT = "${packages.module.m_%s}/assets" % ASSET_MODULE_NAME
# this repository's layer over AgiBot's robot.usda: base_link as the articulation root
USD_FILE = "g2_base_root.usda"

# component: (link its first joint hangs off, end link, frame parent)
# Every frame hangs off `base`, whose frame is base_link. The torso's first joint also
# hangs off base_link, so its frame under `base` is the identity.
LIMBS = {
    "torso": ("base_link", "body_link5", "base"),
    "head": ("body_link5", "head_link3", "torso"),
    "left-arm": ("arm_base_link", "arm_l_end_link", "torso"),
    "right-arm": ("arm_base_link", "arm_r_end_link", "torso"),
}
# gripper: (arm, the one actuated finger joint, tool centre link)
GRIPPERS = {
    "left-gripper": ("left-arm", "idx41_gripper_l_outer_joint1", "gripper_l_center_link"),
    "right-gripper": ("right-arm", "idx81_gripper_r_outer_joint1", "gripper_r_center_link"),
}
# genie_sim@4b0790e source/geniesim_teleop/src/geniesim_teleop/config/gripper.py:
# the OmniPicker's actuated joint runs 0 (closed) to 0.785 rad (open)
GRIPPER_OPEN_RAD, GRIPPER_CLOSED_RAD = 0.785, 0.0
WHEELS = ("lwheel_front", "lwheel_rear", "rwheel_front", "rwheel_rear")
# camera: (AgiBot's camera prim, component whose end link it rides on, width, height, depth)
CAMERAS = {
    "head-cam": ("Head_Front_Camera", "head", 640, 400, True),
    "left-wrist-cam": ("Left_Camera", "left-arm", 640, 480, False),
    "right-wrist-cam": ("Right_Camera", "right-arm", 640, 480, False),
}
# The USD has no lidar or IMU prims. These are stand-ins: an OS1-32 preset on the
# front of the chassis and an IMU on the chassis link.
LIDAR_SENSOR = "ouster_os1_32"
# Ahead of the chassis shell, which ends 384 mm in front of base_link. Inside the shell,
# at (300, 0, 150), a scan held about 100 points; here, about 12,800 with two boxes in
# view (evidence/live/r4-lidar-*, 2026-12-06).
LIDAR_IN_BASE_LINK_MM = (450.0, 0.0, 100.0)
CHASSIS_LINK = "base_link"
# A camera standing in the world for a person to watch the whole robot: in front of it
# (+x is the robot's forward), off to its right, above head height, aimed at its middle.
# About 4.4 m away, so the robot stays in frame while the base drives a metre either way.
OVERVIEW_POSITION_M = (3.4, -2.7, 2.0)
OVERVIEW_TARGET_M = (0.0, 0.0, 0.9)
OVERVIEW_SIZE = (1280, 720)
OVERVIEW_FOV_DEG = 70.0
# base_link is the articulation root link, whose velocities Isaac cannot read through a
# rigid-body view; chassis_link is fixed to it with no offset
IMU_LINK = "chassis_link"
# USD cameras look along -Z with +Y up; Viam camera frames look along +Z with +Y down
_USD_TO_OPTICAL = (0.0, 1.0, 0.0, 0.0)


def _frame(parent: str, pose: g2model.Pose | None = None) -> dict[str, Any]:
    frame: dict[str, Any] = {"parent": parent}
    if pose is not None:
        (x, y, z), quat = pose
        norm = math.sqrt(sum(v * v for v in quat))
        # round, then keep every part inside [-1, 1]
        qw, qx, qy, qz = (max(-1.0, min(1.0, round(v / norm, 6))) for v in quat)
        frame["translation"] = {"x": round(x * 1000, 3), "y": round(y * 1000, 3), "z": round(z * 1000, 3)}
        frame["orientation"] = {
            "type": "quaternion",
            # lowercase keys: viam-server ignores their case, the Viam app's schema does not
            "value": {"w": qw, "x": qx, "y": qy, "z": qz},
        }
    return frame


def _component(name: str, kind: str, api: str, attributes: dict[str, Any], frame=None, depends_on=()):
    component: dict[str, Any] = {
        "name": name,
        "api": api,
        "model": f"{ISAAC_MODULE_ID}:{kind}",
        "attributes": attributes if kind == "world" else {"world": WORLD, **attributes},
    }
    if frame is not None:
        component["frame"] = frame
    if depends_on:
        component["depends_on"] = list(depends_on)
    return component


def build(
    model: dict[str, Any], asset_root: str = DEFAULT_ASSET_ROOT, isaac: IsaacModule = UPSTREAM_ISAAC
) -> dict[str, Any]:
    if len(isaac.model_prefix.split(":")) != 2 or not all(isaac.model_prefix.split(":")):
        raise ValueError(f"model_prefix must be namespace:family, not {isaac.model_prefix!r}")
    built = _build(model, asset_root)
    built["modules"][0] = {**built["modules"][0], "module_id": isaac.module_id, "version": isaac.version}
    for component in built["components"]:
        kind = component["model"].rsplit(":", 1)[1]
        component["model"] = f"{isaac.model_prefix}:{kind}"
    return built


def _build(model: dict[str, Any], asset_root: str) -> dict[str, Any]:
    components = [
        _component("world", "world", "rdk:component:generic", {"headless": True, "livestream": False}),
    ]

    # Where base_link starts: the root prim lifted so the wheels rest on the ground.
    spawn = (0.0, 0.0, round(-model["lowest_point_in_root_z_m"], 5))

    for name, (base_link, end_link, parent) in LIMBS.items():
        attrs: dict[str, Any] = {
            "prim_path": PRIM,
            "joint_names": g2model.chain(model, base_link, end_link),
            "end_effector_prim": f"{PRIM}/{end_link}",
        }
        if name == LOADER:
            # The arm that loads the robot file; the others attach to its articulation.
            # The module places what it loads from `position` (metres, world). It uses a
            # frame for that only when the frame's parent is the world, and this one's is not.
            attrs = {"usd_path": f"{asset_root}/{USD_FILE}", "position": list(spawn), **attrs}
            depends = ()
        else:
            depends = (LOADER,)
        parent_end = CHASSIS_LINK if parent == "base" else LIMBS[parent][1]
        frame = _frame(parent, g2model.pose_in(model, base_link, parent_end))
        components.append(_component(name, "arm", "rdk:component:arm", attrs, frame, depends))

    for name, (arm, joint, centre_link) in GRIPPERS.items():
        arm_end = LIMBS[arm][1]
        if g2model.chain(model, arm_end, model["joints"][joint]["body1"]) != [joint]:
            raise ValueError(f"{name}: {joint} does not hang off {arm_end}")
        tool = g2model.pose_in(model, centre_link, arm_end)
        components.append(
            _component(
                name,
                "gripper",
                "rdk:component:gripper",
                {
                    "arm": arm,
                    "joint_names": [joint],
                    "position_unit": "rad",
                    "open_position": GRIPPER_OPEN_RAD,
                    "closed_position": GRIPPER_CLOSED_RAD,
                    "tcp_offset_m": round(math.dist(tool[0], (0, 0, 0)), 5),
                },
                _frame(arm, tool),
            )
        )

    components.append(
        _component(
            "base",
            "base",
            "rdk:component:base",
            {
                "prim_path": PRIM,
                "swerve_modules": [
                    {
                        "steer_joint": g2model.chain(model, CHASSIS_LINK, f"chassis_{wheel}_link1")[-1],
                        "drive_joint": g2model.chain(model, f"chassis_{wheel}_link1", f"chassis_{wheel}_link2")[-1],
                    }
                    for wheel in WHEELS
                ],
                "wheel_radius_m": round(model["wheel_radius_m"], 4),
                "forward_axis": "+x",
                "chassis_link": CHASSIS_LINK,
            },
            # the one frame given in the world: base_link where the robot spawns
            _frame("world", (spawn, (1.0, 0.0, 0.0, 0.0))),
            (LOADER,),
        )
    )

    for name, (usd_camera, owner, width, height, depth) in CAMERAS.items():
        listed = model["cameras"][usd_camera]
        if listed["fisheye"]:
            raise ValueError(f"{name}: {usd_camera} is a fisheye; the module's cameras are pinhole")
        owner_end = LIMBS[owner][1]
        in_link = (tuple(listed["position_in_link"]), tuple(listed["orientation_wxyz_in_link"]))
        position, usd_quat = g2model.compose(g2model.pose_in(model, listed["link"], owner_end), in_link)
        attrs = {
            "parent_prim": f"{PRIM}/{owner_end}",
            "width": width,
            "height": height,
            "fov_deg": round(
                math.degrees(2 * math.atan(listed["horizontal_aperture"] / (2 * listed["focal_length"]))), 2
            ),
        }
        if depth:
            attrs["depth"] = True
        components.append(
            _component(
                name,
                "camera",
                "rdk:component:camera",
                attrs,
                _frame(owner, (position, g2model.quat_mul(usd_quat, _USD_TO_OPTICAL))),
                ("torso",),
            )
        )

    components.append(
        _component(
            "lidar",
            "lidar",
            "rdk:component:camera",
            {"sensor": LIDAR_SENSOR, "parent_prim": f"{PRIM}/{CHASSIS_LINK}"},
            _frame("base", (tuple(v / 1000 for v in LIDAR_IN_BASE_LINK_MM), (1.0, 0.0, 0.0, 0.0))),
            ("torso",),
        )
    )
    components.append(
        _component(
            "imu",
            "movement_sensor",
            "rdk:component:movement_sensor",
            {"prim_path": f"{PRIM}/{IMU_LINK}"},
            _frame("base", g2model.pose_in(model, IMU_LINK, CHASSIS_LINK)),
            ("torso",),
        )
    )

    # The module takes a world camera's position from its frame and its aim from `target`.
    overview = _component(
        "overview-cam",
        "camera",
        "rdk:component:camera",
        {
            "target": list(OVERVIEW_TARGET_M),
            "width": OVERVIEW_SIZE[0],
            "height": OVERVIEW_SIZE[1],
            "fov_deg": OVERVIEW_FOV_DEG,
        },
        {"parent": "world", "translation": dict(zip("xyz", (round(v * 1000, 3) for v in OVERVIEW_POSITION_M)))},
    )
    components.append(overview)

    return {
        "modules": [
            {"type": "registry", "name": "isaac-sim", "module_id": ISAAC_MODULE_ID, "version": ISAAC_MODULE_VERSION},
            {"type": "registry", "name": ASSET_MODULE_NAME, "module_id": ASSET_MODULE_ID, "version": ASSET_MODULE_VERSION},
        ],
        "components": components,
    }
