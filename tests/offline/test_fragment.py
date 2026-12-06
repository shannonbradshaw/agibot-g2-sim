"""The fragment against the listing of the USD: every name it uses exists, every
driven joint has exactly one component, and frames agree with the robot file."""

import json
import math
import pathlib
import re

import pytest

from g2sim import assets, fragment
from g2sim import model as g2model

MODEL = g2model.load_model()
FRAGMENT_PATH = pathlib.Path(__file__).parent.parent.parent / "fragment" / "agibot-g2-isaac.json"
FRAGMENT = json.loads(FRAGMENT_PATH.read_text())
COMPONENTS = {c["name"]: c for c in FRAGMENT["components"]}
PRIM = "/World/g2"
ISAAC_MODELS = {  # viam-labs:isaac-sim meta.json at tag 0.0.7-rc4
    "world": "rdk:component:generic",
    "arm": "rdk:component:arm",
    "camera": "rdk:component:camera",
    "lidar": "rdk:component:camera",
    "gripper": "rdk:component:gripper",
    "base": "rdk:component:base",
    "movement_sensor": "rdk:component:movement_sensor",
}
ARMS = ("torso", "head", "left-arm", "right-arm")


def _link(prim_path):
    assert prim_path.startswith(PRIM + "/"), prim_path
    return prim_path[len(PRIM) + 1 :]


def _attrs(name):
    return COMPONENTS[name]["attributes"]


# --- form ------------------------------------------------------------------


def test_committed_fragment_is_what_the_builder_makes():
    assert FRAGMENT == fragment.build(MODEL)


def test_component_names_are_the_agreed_ones():
    assert list(COMPONENTS) == [
        "world", "torso", "head", "left-arm", "right-arm", "left-gripper", "right-gripper",
        "base", "head-cam", "left-wrist-cam", "right-wrist-cam", "lidar", "imu",
    ]
    assert len(COMPONENTS) == len(FRAGMENT["components"])  # no duplicate names


def test_every_component_is_a_model_the_isaac_module_serves():
    for name, component in COMPONENTS.items():
        namespace, family, kind = component["model"].split(":")
        assert (namespace, family) == ("viam-labs", "isaac-sim"), name
        assert component["api"] == ISAAC_MODELS[kind], name
        assert isinstance(component["attributes"], dict), name
        if kind != "world":
            assert component["attributes"]["world"] == "world", name


def test_modules_are_pinned_to_exact_versions():
    modules = {m["module_id"]: m for m in FRAGMENT["modules"]}
    assert set(modules) == {"viam-labs:isaac-sim", fragment.ASSET_MODULE_ID}
    assert modules["viam-labs:isaac-sim"]["version"] == "0.0.7-rc4"
    for module in modules.values():
        assert module["type"] == "registry"
        assert re.fullmatch(r"\d+\.\d+\.\d+(-[\w.]+)?", module["version"]), module


def test_exactly_one_world_running_headless():
    worlds = [c for c in COMPONENTS.values() if c["model"].endswith(":world")]
    assert len(worlds) == 1
    assert worlds[0]["attributes"]["headless"] is True


# --- the robot file ----------------------------------------------------------


def test_only_the_torso_loads_the_usd_and_from_the_asset_module():
    loaders = [n for n, c in COMPONENTS.items() if "usd_path" in c["attributes"]]
    assert loaders == ["torso"]
    usd_path = _attrs("torso")["usd_path"]
    placeholder = "${packages.module.m_%s}/" % fragment.ASSET_MODULE_NAME
    assert usd_path.startswith(placeholder)
    # the path inside the module archive is a file the lock fetches
    # our wrapper layer, which sits beside AgiBot's folder and references its robot.usda
    assert usd_path[len(placeholder) :] == "assets/" + assets.WRAPPER_NAME
    dests = {f["dest"] for f in assets.load_lock()["sources"]["g2_usd"]["files"]}
    assert "G2_crsB_omnipicker/robot.usda" in dests
    assert "@./G2_crsB_omnipicker/robot.usda@" in assets.WRAPPER_SOURCE.read_text()
    assert any(m["name"] == fragment.ASSET_MODULE_NAME for m in FRAGMENT["modules"])


def test_robot_spawns_with_its_wheels_on_the_ground():
    position, quat = _frame_pose("torso")
    assert COMPONENTS["torso"]["frame"]["parent"] == "world"
    assert position == pytest.approx((0, 0, -MODEL["lowest_point_in_root_z_m"]), abs=1e-4)
    assert quat == pytest.approx((1, 0, 0, 0))


def test_everything_on_the_robot_waits_for_the_torso():
    for name, component in COMPONENTS.items():
        if name in ("world", "torso"):
            continue
        attrs = component["attributes"]
        on_robot = [v for v in attrs.values() if isinstance(v, str) and v.startswith(PRIM)]
        if on_robot or "arm" in attrs:
            deps = set(component.get("depends_on", []))
            assert "torso" in deps or attrs.get("arm") in ARMS, name


# --- joints ------------------------------------------------------------------


def _mapped_joints():
    mapped = []
    for name in ARMS:
        mapped += _attrs(name)["joint_names"]
    for name in ("left-gripper", "right-gripper"):
        mapped += _attrs(name)["joint_names"]
    for module in _attrs("base")["swerve_modules"]:
        mapped += [module["steer_joint"], module["drive_joint"]]
    return mapped


def test_every_joint_in_the_fragment_is_a_driven_joint_of_the_usd():
    driven = set(g2model.driven_joints(MODEL))
    for joint in _mapped_joints():
        assert joint in MODEL["joints"], joint
        assert joint in driven, joint


def test_every_driven_joint_has_exactly_one_component():
    mapped = _mapped_joints()
    assert len(mapped) == len(set(mapped)), "a joint is driven by two components"
    assert set(mapped) == set(g2model.driven_joints(MODEL))


def test_the_26_degrees_of_freedom_agibot_counts_are_all_there():
    # AgiBot's spec: 2 x 7 arm, 3 neck, 5 waist and leg, 4 chassis (one per wheel module)
    counts = {name: len(_attrs(name)["joint_names"]) for name in ARMS}
    assert counts == {"torso": 5, "head": 3, "left-arm": 7, "right-arm": 7}
    assert len(_attrs("base")["swerve_modules"]) == 4
    assert sum(counts.values()) + 4 == 26


@pytest.mark.parametrize("name", ARMS)
def test_arm_joints_are_one_unbroken_chain_ending_at_the_end_effector(name):
    attrs = _attrs(name)
    assert attrs["prim_path"] == PRIM
    joints = [MODEL["joints"][j] for j in attrs["joint_names"]]
    for parent, child in zip(joints, joints[1:]):
        assert parent["body1"] == child["body0"]
    end = _link(attrs["end_effector_prim"])
    assert g2model.chain(MODEL, joints[0]["body0"], end) == attrs["joint_names"]


def test_swerve_modules_pair_each_steer_joint_with_its_wheel():
    base = _attrs("base")
    assert base["prim_path"] == PRIM
    assert base["chassis_link"] in MODEL["links"]
    assert base["wheel_radius_m"] == pytest.approx(MODEL["wheel_radius_m"], abs=1e-3)
    seen = set()
    for module in base["swerve_modules"]:
        steer, drive = MODEL["joints"][module["steer_joint"]], MODEL["joints"][module["drive_joint"]]
        assert steer["body1"] == drive["body0"]  # the wheel hangs off its own steering link
        assert steer["upper_deg"] is not None and drive["upper_deg"] is None  # steer is limited, the wheel spins
        seen.add(module["steer_joint"])
    assert len(seen) == 4


@pytest.mark.parametrize("name,arm", [("left-gripper", "left-arm"), ("right-gripper", "right-arm")])
def test_gripper_drives_the_one_actuated_finger_joint_within_its_limits(name, arm):
    attrs = _attrs(name)
    assert attrs["arm"] == arm
    (joint_name,) = attrs["joint_names"]
    joint = MODEL["joints"][joint_name]
    assert joint["driven"] and not joint["mimic_of"]
    assert attrs["position_unit"] == "rad"
    lower, upper = math.radians(joint["lower_deg"]), math.radians(joint["upper_deg"])
    for key in ("open_position", "closed_position"):
        assert lower - 1e-6 <= attrs[key] <= upper + 1e-6
    assert attrs["open_position"] > attrs["closed_position"]  # genie_sim: 0 closed, 0.785 open
    # the finger hangs off the arm's own end link
    arm_end = _link(_attrs(arm)["end_effector_prim"])
    assert g2model.chain(MODEL, arm_end, joint["body1"]) == [joint_name]


# --- frames, cameras, sensors ----------------------------------------------


def test_every_frame_parent_is_the_world_or_another_component():
    for name, component in COMPONENTS.items():
        if name == "world":
            continue
        assert component["frame"]["parent"] in {"world", *COMPONENTS} - {name}, name


def test_grippers_are_framed_under_their_arm_as_the_module_requires():
    for name in ("left-gripper", "right-gripper"):
        assert COMPONENTS[name]["frame"]["parent"] == _attrs(name)["arm"]


def _frame_pose(name):
    frame = COMPONENTS[name]["frame"]
    t = frame.get("translation", {"x": 0, "y": 0, "z": 0})
    q = frame.get("orientation", {"value": {"W": 1, "X": 0, "Y": 0, "Z": 0}})
    assert q.get("type", "quaternion") == "quaternion"
    value = q["value"]
    return (t["x"] / 1000, t["y"] / 1000, t["z"] / 1000), (value["W"], value["X"], value["Y"], value["Z"])


def _same_rotation(a, b, tol=1e-4):
    return abs(abs(sum(x * y for x, y in zip(a, b))) - 1) < tol


@pytest.mark.parametrize("name", ["head", "left-arm", "right-arm"])
def test_limb_frames_place_each_base_link_where_the_usd_has_it(name):
    parent = COMPONENTS[name]["frame"]["parent"]
    parent_end = _link(_attrs(parent)["end_effector_prim"])
    base_link = MODEL["joints"][_attrs(name)["joint_names"][0]]["body0"]
    position, quat = g2model.pose_in(MODEL, base_link, parent_end)
    got_position, got_quat = _frame_pose(name)
    assert got_position == pytest.approx(position, abs=1e-4)
    assert _same_rotation(got_quat, quat)


@pytest.mark.parametrize(
    "name,usd_camera,owner",
    [("head-cam", "Head_Front_Camera", "head"), ("left-wrist-cam", "Left_Camera", "left-arm"), ("right-wrist-cam", "Right_Camera", "right-arm")],
)
def test_cameras_sit_where_agibots_cameras_are_looking_the_same_way(name, usd_camera, owner):
    attrs = _attrs(name)
    # the camera hangs off the end link of the component its frame names
    assert COMPONENTS[name]["frame"]["parent"] == owner
    assert attrs["parent_prim"] == _attrs(owner)["end_effector_prim"]
    parent_link = _link(attrs["parent_prim"])
    listed = MODEL["cameras"][usd_camera]
    assert not listed["fisheye"]
    in_link = (tuple(listed["position_in_link"]), tuple(listed["orientation_wxyz_in_link"]))
    expected = g2model.compose(g2model.pose_in(MODEL, listed["link"], parent_link), in_link)
    position, quat = _frame_pose(name)
    assert position == pytest.approx(expected[0], abs=1e-4)
    # same optical axis: USD looks along -Z, a Viam camera frame along +Z
    usd_forward = g2model.quat_rotate(expected[1], (0, 0, -1))
    viam_forward = g2model.quat_rotate(quat, (0, 0, 1))
    assert viam_forward == pytest.approx(usd_forward, abs=1e-4)
    # same image up: USD +Y is up, in a Viam camera frame +Y points down the image
    assert g2model.quat_rotate(quat, (0, -1, 0)) == pytest.approx(g2model.quat_rotate(expected[1], (0, 1, 0)), abs=1e-4)
    # field of view from the USD lens
    hfov = math.degrees(2 * math.atan(listed["horizontal_aperture"] / (2 * listed["focal_length"])))
    assert attrs["fov_deg"] == pytest.approx(hfov, abs=0.1)


def test_head_camera_serves_depth():
    assert _attrs("head-cam")["depth"] is True


def test_lidar_and_imu_ride_on_the_chassis():
    lidar, imu = _attrs("lidar"), _attrs("imu")
    assert _link(lidar["parent_prim"]) == "base_link"
    assert lidar["sensor"] in {"rplidar_s2e", "ouster_os1_32", "robosense_vega"}
    # Not base_link itself: it is the articulation root link, and Isaac cannot read a
    # root link's velocities through a rigid-body view (live run, 2026-12-06). The IMU
    # reads chassis_link, which a fixed joint holds on base_link with no offset.
    imu_link = _link(imu["prim_path"])
    assert imu_link != "base_link"
    (mount,) = [j for j in MODEL["joints"].values() if j["body1"] == imu_link]
    assert mount["type"] == "fixed" and mount["body0"] == "base_link"
    position, quat = g2model.pose_in(MODEL, imu_link, "base_link")
    assert position == pytest.approx((0, 0, 0), abs=1e-6) and abs(quat[0]) == pytest.approx(1, abs=1e-6)
    assert COMPONENTS["lidar"]["frame"]["parent"] == "base"


def test_every_prim_path_in_the_fragment_is_a_link_of_the_usd():
    for name, component in COMPONENTS.items():
        for key, value in component["attributes"].items():
            if isinstance(value, str) and value.startswith(PRIM + "/"):
                assert _link(value) in MODEL["links"], (name, key, value)


def test_fragment_holds_no_secrets_or_machine_paths():
    text = FRAGMENT_PATH.read_text()
    for banned in ("/Users/", "/home/", "/root/", "api_key", "secret", "key_id"):
        assert banned not in text


# --- builder edges -----------------------------------------------------------


def test_builder_refuses_a_listing_missing_a_joint_it_needs():
    broken = json.loads(json.dumps(MODEL))
    del broken["joints"]["idx23_arm_l_joint3"]
    with pytest.raises(ValueError, match="no chain"):
        fragment.build(broken)


def test_builder_refuses_a_fisheye_camera_as_a_pinhole_source():
    broken = json.loads(json.dumps(MODEL))
    broken["cameras"]["Head_Front_Camera"]["fisheye"] = True
    with pytest.raises(ValueError, match="fisheye"):
        fragment.build(broken)


def test_asset_root_can_point_at_an_archive_package_instead():
    built = fragment.build(MODEL, asset_root="${packages.archive.agibot-g2-assets}")
    torso = next(c for c in built["components"] if c["name"] == "torso")
    assert torso["attributes"]["usd_path"] == "${packages.archive.agibot-g2-assets}/" + assets.WRAPPER_NAME
