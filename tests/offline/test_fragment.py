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
        "base", "head-cam", "left-wrist-cam", "right-wrist-cam", "lidar", "imu", "overview-cam",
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


def test_asset_module_is_not_pinned_below_the_first_correctly_licensed_version():
    # 0.1.0 carries a NOTICE that labels the wrapper layer MIT; 0.1.1 is the first with the right one
    module = next(m for m in FRAGMENT["modules"] if m["module_id"] == fragment.ASSET_MODULE_ID)
    version = tuple(int(part) for part in module["version"].split("-")[0].split("."))
    assert version >= (0, 1, 1)
    assert module["version"] == fragment.ASSET_MODULE_VERSION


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
    # the wrapper layer, which sits beside AgiBot's folder and references its robot.usda
    assert usd_path[len(placeholder) :] == "assets/" + assets.WRAPPER_NAME
    dests = {f["dest"] for f in assets.load_lock()["sources"]["g2_usd"]["files"]}
    assert "G2_crsB_omnipicker/robot.usda" in dests
    assert "@./G2_crsB_omnipicker/robot.usda@" in assets.WRAPPER_SOURCE.read_text()
    assert any(m["name"] == fragment.ASSET_MODULE_NAME for m in FRAGMENT["modules"])


def test_robot_spawns_with_its_wheels_on_the_ground():
    # the module places what an arm loads from its `position` attribute (metres, world)
    lift = -MODEL["lowest_point_in_root_z_m"]
    assert _attrs("torso")["position"] == pytest.approx([0, 0, lift], abs=1e-6)
    # and the frame system is told the same thing once, on the base
    position, quat = _frame_pose("base")
    assert COMPONENTS["base"]["frame"]["parent"] == "world"
    assert position == pytest.approx((0, 0, lift), abs=1e-6)
    assert quat == pytest.approx((1, 0, 0, 0))


def _world_pose(name):
    """A component's frame in the world at the zero pose, by walking its frame parents.
    A frame under an arm is relative to that arm's end, so the arm's own length is added."""
    pose = _frame_pose(name)
    parent = COMPONENTS[name]["frame"]["parent"]
    seen = {name}
    while parent != "world":
        assert parent not in seen, "frame cycle"
        seen.add(parent)
        if parent in ARMS:
            base_link = MODEL["joints"][_attrs(parent)["joint_names"][0]]["body0"]
            end_link = _link(_attrs(parent)["end_effector_prim"])
            pose = g2model.compose(g2model.pose_in(MODEL, end_link, base_link), pose)
        pose = g2model.compose(_frame_pose(parent), pose)
        parent = COMPONENTS[parent]["frame"]["parent"]
    return pose


def _usd_world(link, in_link=((0, 0, 0), (1, 0, 0, 0))):
    """Where the USD has a pose given in `link`, with the robot spawned as the fragment spawns it."""
    spawn = (tuple(_attrs("torso")["position"]), (1.0, 0.0, 0.0, 0.0))
    root = (tuple(MODEL["links"][link]["position_in_root"]), tuple(MODEL["links"][link]["orientation_wxyz_in_root"]))
    return g2model.compose(spawn, g2model.compose(root, in_link))


def test_every_frame_hangs_off_the_base_so_it_stays_related_when_the_base_drives():
    for name in COMPONENTS:
        if name in ("world", "base", "overview-cam"):  # the overview camera stands in the world
            continue
        parent, hops = COMPONENTS[name]["frame"]["parent"], 0
        while parent not in ("base", "world"):
            parent, hops = COMPONENTS[parent]["frame"]["parent"], hops + 1
            assert hops < 6
        assert parent == "base", name


@pytest.mark.parametrize(
    "name,link",
    [("base", "base_link"), ("torso", "base_link"), ("head", "body_link5"), ("left-arm", "arm_base_link"),
     ("right-arm", "arm_base_link"), ("left-gripper", "gripper_l_center_link"),
     ("right-gripper", "gripper_r_center_link"), ("imu", "chassis_link")],
)
def test_frame_system_and_simulator_agree_on_where_each_link_is(name, link):
    # one test for the whole chain: a 40 mm disagreement between two frames fails here
    position, quat = _world_pose(name)
    expected_position, expected_quat = _usd_world(link)
    assert position == pytest.approx(expected_position, abs=2e-4)
    assert _same_rotation(quat, expected_quat)


@pytest.mark.parametrize(
    "name,usd_camera", [("head-cam", "Head_Front_Camera"), ("left-wrist-cam", "Left_Camera"), ("right-wrist-cam", "Right_Camera")]
)
def test_camera_frames_reach_agibots_camera_positions_in_the_world(name, usd_camera):
    listed = MODEL["cameras"][usd_camera]
    expected, _ = _usd_world(listed["link"], (tuple(listed["position_in_link"]), tuple(listed["orientation_wxyz_in_link"])))
    assert _world_pose(name)[0] == pytest.approx(expected, abs=3e-4)


def test_lidar_frame_is_its_pose_on_base_link_in_the_world_too():
    offset = tuple(v / 1000 for v in fragment.LIDAR_IN_BASE_LINK_MM)
    position, quat = _world_pose("lidar")
    expected_position, expected_quat = _usd_world("base_link", (offset, (1, 0, 0, 0)))
    assert position == pytest.approx(expected_position, abs=2e-4)
    assert _same_rotation(quat, expected_quat)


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


def test_joint_counts_per_component():
    # AgiBot's spec counts 26 degrees of freedom: 14 arm, 3 neck, 5 waist and leg, and one
    # per wheel module. The USD drives 32 joints: those 22 limb joints, a steer and a roll
    # joint in each of the 4 wheel modules, and one joint per gripper.
    counts = {name: len(_attrs(name)["joint_names"]) for name in ARMS}
    assert counts == {"torso": 5, "head": 3, "left-arm": 7, "right-arm": 7}
    assert len(_attrs("base")["swerve_modules"]) == 4
    assert [len(_attrs(g)["joint_names"]) for g in ("left-gripper", "right-gripper")] == [1, 1]
    assert len(_mapped_joints()) == 32 == len(g2model.driven_joints(MODEL))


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


@pytest.mark.parametrize(
    "name,centre_link", [("left-gripper", "gripper_l_center_link"), ("right-gripper", "gripper_r_center_link")]
)
def test_gripper_frame_is_agibots_tool_centre_and_tcp_offset_is_its_distance(name, centre_link):
    arm_end = _link(_attrs(_attrs(name)["arm"])["end_effector_prim"])
    expected_position, expected_quat = g2model.pose_in(MODEL, centre_link, arm_end)
    assert math.dist(expected_position, (0, 0, 0)) > 0.1  # a real offset, so a dropped frame cannot pass
    assert "translation" in COMPONENTS[name]["frame"]
    position, quat = _frame_pose(name)
    assert position == pytest.approx(expected_position, abs=1e-4)
    assert _same_rotation(quat, expected_quat)
    assert _attrs(name)["tcp_offset_m"] == pytest.approx(math.dist(expected_position, (0, 0, 0)), abs=1e-4)


def test_every_quaternion_in_the_fragment_is_unit_length_with_no_part_above_one():
    for name, component in COMPONENTS.items():
        value = component.get("frame", {}).get("orientation", {}).get("value")
        if value:
            assert max(abs(v) for v in value.values()) <= 1.0, name
            assert sum(v * v for v in value.values()) == pytest.approx(1.0, abs=1e-5), name


# What the Viam app accepts in a fragment's frame (its config schema, read 2026-12-07):
# parent is a string; translation, when present, has numbers x, y, z; orientation, when
# present, is one of four types whose value has exactly these lowercase keys. viam-server
# reads the keys without regard to case, so only the app rejects "W", "X", "Y", "Z":
# it refused to save this fragment with "components: Invalid input".
APP_ORIENTATION_KEYS = {
    "quaternion": {"x", "y", "z", "w"},
    "ov_degrees": {"x", "y", "z", "th"},
    "ov_radians": {"x", "y", "z", "th"},
    "euler_angles": {"roll", "pitch", "yaw"},
}


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


@pytest.mark.parametrize("name", [c["name"] for c in FRAGMENT["components"] if "frame" in c])
def test_frame_has_the_form_the_viam_app_accepts(name):
    frame = COMPONENTS[name]["frame"]
    assert set(frame) <= {"parent", "translation", "orientation", "geometry"}
    assert isinstance(frame["parent"], str) and frame["parent"]
    if "translation" in frame:
        assert set(frame["translation"]) == {"x", "y", "z"}
        assert all(_is_number(v) for v in frame["translation"].values())
    if "orientation" in frame:
        orientation = frame["orientation"]
        assert set(orientation) == {"type", "value"}
        assert orientation["type"] in APP_ORIENTATION_KEYS
        assert set(orientation["value"]) == APP_ORIENTATION_KEYS[orientation["type"]]  # lowercase, exactly
        assert all(_is_number(v) for v in orientation["value"].values())


def test_every_component_but_the_world_has_a_frame():
    assert [c["name"] for c in FRAGMENT["components"] if "frame" not in c] == ["world"]


def _frame_pose(name):
    frame = COMPONENTS[name]["frame"]
    t = frame.get("translation", {"x": 0, "y": 0, "z": 0})
    q = frame.get("orientation", {"value": {"w": 1, "x": 0, "y": 0, "z": 0}})
    assert q.get("type", "quaternion") == "quaternion"
    value = q["value"]
    return (t["x"] / 1000, t["y"] / 1000, t["z"] / 1000), (value["w"], value["x"], value["y"], value["z"])


def _same_rotation(a, b, tol=1e-4):
    return abs(abs(sum(x * y for x, y in zip(a, b))) - 1) < tol


@pytest.mark.parametrize("name", ["torso", "head", "left-arm", "right-arm"])
def test_limb_frames_place_each_base_link_where_the_usd_has_it(name):
    parent = COMPONENTS[name]["frame"]["parent"]
    parent_end = "base_link" if parent == "base" else _link(_attrs(parent)["end_effector_prim"])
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


def _overview():
    """The overview camera's position, target and the unit axes of its view."""
    component = COMPONENTS["overview-cam"]
    position, _ = _frame_pose("overview-cam")
    target = tuple(component["attributes"]["target"])
    forward = tuple(t - p for t, p in zip(target, position))
    distance = math.sqrt(sum(v * v for v in forward))
    forward = tuple(v / distance for v in forward)
    right = (forward[1], -forward[0], 0.0)  # forward x up, for a camera held level
    norm = math.hypot(right[0], right[1])
    right = tuple(v / norm for v in right)
    up = (
        right[1] * forward[2] - right[2] * forward[1],
        right[2] * forward[0] - right[0] * forward[2],
        right[0] * forward[1] - right[1] * forward[0],
    )
    return component, position, target, distance, forward, right, up


def test_overview_camera_is_a_world_camera_aimed_with_target():
    component, position, target, distance, *_ = _overview()
    attrs = component["attributes"]
    assert component["model"] == "viam-labs:isaac-sim:camera" and component["api"] == "rdk:component:camera"
    assert component["frame"]["parent"] == "world"
    # the module takes the position from the frame and the aim from `target`; an
    # orientation in the frame, a `position` attribute or a parent prim would conflict
    assert "orientation" not in component["frame"]
    assert "position" not in attrs and "parent_prim" not in attrs and "prim_path" not in attrs
    assert len(target) == 3 and all(isinstance(v, (int, float)) for v in target)
    assert attrs["width"] >= 640 and attrs["height"] >= 360 and 30 <= attrs["fov_deg"] <= 90
    assert "depends_on" not in component  # it needs only the world, which `world` names


def test_overview_camera_looks_at_the_robot_from_the_front_three_quarter():
    _, position, target, distance, *_ = _overview()
    spawn = _attrs("torso")["position"]
    # aimed at the middle of the standing robot (1.79 m tall at the zero pose)
    assert math.hypot(target[0] - spawn[0], target[1] - spawn[1]) < 0.3
    assert 0.6 < target[2] < 1.2
    # in front of the robot (+x is forward), off to one side, above head height, not too far
    assert position[0] > 1.5 and abs(position[1]) > 1.5 and 1.5 < position[2] < 3.0
    assert 3.5 < distance < 7.0


@pytest.mark.parametrize("base_shift", [(0.0, 0.0), (1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)])
def test_overview_camera_keeps_every_link_in_frame_while_the_base_drives_a_metre(base_shift):
    component, position, _, _, forward, right, up = _overview()
    attrs = component["attributes"]
    half_h = math.radians(attrs["fov_deg"]) / 2
    half_v = math.atan(math.tan(half_h) * attrs["height"] / attrs["width"])
    spawn = _attrs("torso")["position"]
    points = [
        tuple(a + b for a, b in zip(link["position_in_root"], (spawn[0] + base_shift[0], spawn[1] + base_shift[1], spawn[2])))
        for link in MODEL["links"].values()
    ]
    points.append((base_shift[0], base_shift[1], 0.0))  # the floor under the robot
    for point in points:
        ray = tuple(a - b for a, b in zip(point, position))
        depth = sum(a * b for a, b in zip(ray, forward))
        assert depth > 1.0
        across = math.atan2(sum(a * b for a, b in zip(ray, right)), depth)
        height = math.atan2(sum(a * b for a, b in zip(ray, up)), depth)
        assert abs(across) < 0.9 * half_h, point
        assert abs(height) < 0.9 * half_v, point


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


def test_lidar_is_outside_the_chassis_shell():
    # Live, 2026-12-06: at (300, 0, 150) mm, inside the shell, a scan held about 100 points
    # against about 12,800 outside it (evidence/live/r4-lidar-*).
    shell = MODEL["chassis_shell_in_base_link_m"]
    position, _ = _frame_pose("lidar")
    inside = all(low <= value <= high for value, low, high in zip(position, shell["min"], shell["max"]))
    assert not inside
    assert shell["min"][0] < 0.3 < shell["max"][0]  # the position that failed is inside this box
    assert position[0] > shell["max"][0] + 0.02 and 0.0 < position[2] < shell["max"][2]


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
