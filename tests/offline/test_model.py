"""The committed listing of the G2 USD (joints, links, cameras) and the reader
that makes it. The listing lets the fragment checks run with no network."""

import math

import pytest

from g2sim import model as g2model

MODEL = g2model.load_model()


def test_listing_names_its_source_files_by_sha256():
    from g2sim import assets

    lock = {f["dest"]: f["sha256"] for f in assets.load_lock()["sources"]["g2_usd"]["files"]}
    assert MODEL["source"]["files"]
    for dest, sha in MODEL["source"]["files"].items():
        assert lock[dest] == sha


def test_one_articulation_with_the_expected_joint_counts():
    assert MODEL["default_prim"] == "genie"
    assert MODEL["articulation_root"] == "genie"
    joints = MODEL["joints"]
    by_type = {}
    for joint in joints.values():
        if joint["active"]:
            by_type[joint["type"]] = by_type.get(joint["type"], 0) + 1
    assert by_type == {"revolute": 46, "fixed": 11, "spherical": 4}
    # the base floats: no joint ties a link to the world, and none is switched off
    assert all(j["active"] and j["body0"] and j["body1"] for j in joints.values())
    driven = g2model.driven_joints(MODEL)
    assert len(driven) == 32  # 5 torso, 3 head, 14 arm, 8 wheel (steer + roll), 2 gripper
    # the gripper's closed-loop joints are outside the articulation and never driven
    excluded = {n for n, j in joints.items() if j["excluded_from_articulation"]}
    assert len(excluded) == 4 and all(joints[n]["type"] == "spherical" for n in excluded)
    assert not excluded & set(driven)


def test_every_joint_connects_two_links_in_the_listing():
    for name, joint in MODEL["joints"].items():
        if not joint["active"]:
            continue
        assert joint["body0"] in MODEL["links"], name
        assert joint["body1"] in MODEL["links"], name


def test_mimic_joints_follow_the_driven_gripper_joints():
    mimics = {n: j["mimic_of"] for n, j in MODEL["joints"].items() if j["mimic_of"]}
    assert mimics == {
        "idx31_gripper_l_inner_joint1": "idx41_gripper_l_outer_joint1",
        "idx71_gripper_r_inner_joint1": "idx81_gripper_r_outer_joint1",
    }
    assert not set(mimics) & set(g2model.driven_joints(MODEL))


def test_wheels_are_70_mm_and_reach_below_the_root_prim():
    assert MODEL["wheel_radius_m"] == pytest.approx(0.07, abs=1e-4)
    # the wheels reach 40 mm below the robot's root prim, so the root spawns 40 mm up
    assert MODEL["lowest_point_in_root_z_m"] == pytest.approx(-0.04, abs=1e-3)


def test_cameras_are_listed_with_their_link_and_a_unit_quaternion():
    cameras = MODEL["cameras"]
    assert {"Head_Front_Camera", "Left_Camera", "Right_Camera"} <= set(cameras)
    assert cameras["Head_Front_Camera"]["link"] == "head_link3"
    assert cameras["Left_Camera"]["link"] == "gripper_l_camera_link"
    assert cameras["Right_Camera"]["link"] == "gripper_r_camera_link"
    for name, camera in cameras.items():
        assert camera["link"] in MODEL["links"], name
        assert math.isclose(sum(v * v for v in camera["orientation_wxyz_in_link"]), 1.0, abs_tol=1e-4)
    assert {n for n, c in cameras.items() if c["fisheye"]} == {
        "head_back_fisheye", "head_left_fisheye", "head_right_fisheye",
    }


def test_chain_walks_joints_from_parent_link_to_child_link():
    chain = g2model.chain(MODEL, "base_link", "body_link5")
    assert chain == [f"idx0{i}_body_joint{i}" for i in range(1, 6)]
    assert g2model.chain(MODEL, "arm_base_link", "arm_l_link7")[0] == "idx21_arm_l_joint1"
    with pytest.raises(ValueError, match="no chain"):
        g2model.chain(MODEL, "arm_l_link7", "arm_r_link7")


def test_pose_between_links_composes_and_inverts():
    position, quat = g2model.pose_in(MODEL, "body_link5", "body_link5")
    assert position == pytest.approx((0, 0, 0), abs=1e-6)
    assert [abs(v) for v in quat] == pytest.approx((1, 0, 0, 0), abs=1e-6)
    # the two-arm mount is 308.5 mm above the last torso link, turned 90 degrees
    position, _ = g2model.pose_in(MODEL, "arm_base_link", "body_link5")
    assert math.dist(position, (0, 0, 0)) == pytest.approx(0.3085, abs=1e-4)
    there = g2model.pose_in(MODEL, "arm_l_end_link", "arm_base_link")
    back = g2model.pose_in(MODEL, "arm_base_link", "arm_l_end_link")
    # the listing rounds to 1e-6 m, so a round trip is good to about 1e-5
    assert g2model.compose(there, back)[0] == pytest.approx((0, 0, 0), abs=1e-5)


@pytest.mark.assets
def test_listing_matches_the_fetched_usd(assets_dir):
    pytest.importorskip("pxr")
    fresh = g2model.read_usd(assets_dir / "G2_crsB_omnipicker" / "robot.usda", assets_dir)
    assert fresh == MODEL


def test_listing_has_the_chassis_shell_box():
    shell = MODEL["chassis_shell_in_base_link_m"]
    # base_link's geometry, in base_link's frame: about 0.76 m long
    assert shell["min"][0] == pytest.approx(-0.374, abs=0.01) and shell["max"][0] == pytest.approx(0.384, abs=0.01)
    assert 0.4 < shell["max"][1] - shell["min"][1] < 0.7
    assert shell["min"][2] <= 0.01 and shell["max"][2] > 0.2


def _stage_facts(path):
    """Every prim's applied schemas, attribute values and relationship targets, composed."""
    from pxr import Usd

    stage = Usd.Stage.Open(str(path))
    facts = {}
    for prim in Usd.PrimRange(stage.GetPseudoRoot(), Usd.TraverseInstanceProxies(Usd.PrimAllPrimsPredicate)):
        facts[str(prim.GetPath())] = {
            "type": prim.GetTypeName(),
            "active": prim.IsActive(),
            "schemas": sorted(prim.GetPrimTypeInfo().GetAppliedAPISchemas()),
            "attributes": {a.GetName(): repr(a.Get()) for a in prim.GetAttributes()},
            "relationships": {r.GetName(): [str(t) for t in r.GetTargets()] for r in prim.GetRelationships()},
        }
    return facts


@pytest.fixture
def wrapped_assets(assets_dir, tmp_path):
    """AgiBot's folder (linked, not copied) with our wrapper beside it, away from the shared assets folder."""
    from g2sim import assets

    (tmp_path / "G2_crsB_omnipicker").symlink_to(assets_dir / "G2_crsB_omnipicker", target_is_directory=True)
    return assets.install_wrapper(tmp_path)


@pytest.mark.assets
def test_wrapper_layer_only_moves_the_articulation_root_to_base_link(assets_dir, wrapped_assets):
    # Live finding (2026-12-06): with the root API on /genie, PhysX picked a link at
    # the shoulders as the root link, and the module's spawn pose then threw the robot.
    pytest.importorskip("pxr")
    everything = _stage_facts(assets_dir / "G2_crsB_omnipicker" / "robot.usda")
    wrapped = _stage_facts(wrapped_assets)
    # the wrapper references the robot (the default prim); AgiBot's viewport render
    # settings under /Render are not part of the robot and do not come along
    original = {path: facts for path, facts in everything.items() if path == "/" or path.startswith("/genie")}
    assert {path.split("/")[1] for path in everything if path != "/"} == {"genie", "Render"}
    assert set(original) == set(wrapped) and len(original) > 500
    original.pop("/"), wrapped.pop("/")
    root_apis = ["PhysicsArticulationRootAPI", "PhysxArticulationAPI"]
    differing = sorted(path for path in original if original[path] != wrapped[path])
    assert differing == ["/genie", "/genie/base_link"]
    # /genie loses the two root schemas and nothing else
    assert sorted(set(original["/genie"]["schemas"]) - set(wrapped["/genie"]["schemas"])) == root_apis
    assert set(wrapped["/genie"]["schemas"]) <= set(original["/genie"]["schemas"])
    assert {k: v for k, v in wrapped["/genie"].items() if k != "schemas"} == {
        k: v for k, v in original["/genie"].items() if k != "schemas"
    }
    # base_link gains them and nothing else
    assert sorted(set(wrapped["/genie/base_link"]["schemas"]) - set(original["/genie/base_link"]["schemas"])) == root_apis
    assert set(original["/genie/base_link"]["schemas"]) <= set(wrapped["/genie/base_link"]["schemas"])
    assert wrapped["/genie/base_link"]["relationships"] == original["/genie/base_link"]["relationships"]
    # every articulation setting AgiBot authored on /genie reads the same on base_link
    settings = {k: v for k, v in original["/genie"]["attributes"].items() if k.startswith("physxArticulation:")}
    assert "physxArticulation:enabledSelfCollisions" in settings
    for key, value in settings.items():
        assert wrapped["/genie/base_link"]["attributes"].get(key) == value, key
    added = set(wrapped["/genie/base_link"]["attributes"]) - set(original["/genie/base_link"]["attributes"])
    assert {a for a in added if not a.startswith("physxArticulation:")} == set()
    for key in set(original["/genie/base_link"]["attributes"]):
        assert wrapped["/genie/base_link"]["attributes"][key] == original["/genie/base_link"]["attributes"][key], key


@pytest.mark.assets
def test_listing_of_the_wrapped_stage_differs_only_in_its_root(assets_dir, wrapped_assets):
    pytest.importorskip("pxr")
    wrapped = g2model.read_usd(wrapped_assets, wrapped_assets.parent)
    assert wrapped["articulation_root"] == "base_link" and MODEL["articulation_root"] == "genie"
    for key in MODEL:
        if key not in ("articulation_root", "source"):
            assert wrapped[key] == MODEL[key], key
