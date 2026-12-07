"""A listing of AgiBot's G2 USD: joints, links and cameras at the zero pose.

`read_usd` makes the listing from the fetched files (needs usd-core).
`g2sim/data/g2_crsb_omnipicker.model.json` is that listing, committed, so the
fragment and its checks need neither the 51 MB of USD nor usd-core. The listing
is derived from AgiBot's files and is under CC BY-NC-SA 4.0 (see NOTICE.md).

Poses are (position in metres, quaternion w x y z).
"""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
from typing import Any, Sequence

MODEL_PATH = pathlib.Path(__file__).parent / "data" / "g2_crsb_omnipicker.model.json"
Pose = tuple[tuple[float, float, float], tuple[float, float, float, float]]


def load_model(path: pathlib.Path | str = MODEL_PATH) -> dict[str, Any]:
    return json.loads(pathlib.Path(path).read_text())


def driven_joints(model: dict[str, Any]) -> list[str]:
    """Joints with their own drive: what a controller commands."""
    return [n for n, j in model["joints"].items() if j["driven"] and j["active"]]


def chain(model: dict[str, Any], base_link: str, end_link: str) -> list[str]:
    """Moving joints from base_link down to end_link, in order."""
    parent_of = {
        j["body1"]: (name, j)
        for name, j in model["joints"].items()
        if j["active"] and not j["excluded_from_articulation"]
    }
    names, link = [], end_link
    while link != base_link:
        if link not in parent_of:
            raise ValueError(f"no chain from {base_link} to {end_link}")
        name, joint = parent_of[link]
        if joint["type"] != "fixed":
            names.append(name)
        link = joint["body0"]
    return names[::-1]


# --- quaternion arithmetic (w, x, y, z) -------------------------------------


def quat_mul(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float, float]:
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def quat_conj(q: Sequence[float]) -> tuple[float, float, float, float]:
    return (q[0], -q[1], -q[2], -q[3])


def quat_rotate(q: Sequence[float], v: Sequence[float]) -> tuple[float, float, float]:
    w, x, y, z = quat_mul(quat_mul(q, (0.0, *v)), quat_conj(q))
    return (x, y, z)


def compose(parent: Pose, child: Pose) -> Pose:
    """The pose of `child` (given in parent's frame) in the frame `parent` is given in."""
    rotated = quat_rotate(parent[1], child[0])
    return (
        tuple(p + r for p, r in zip(parent[0], rotated)),
        quat_mul(parent[1], child[1]),
    )


def invert(pose: Pose) -> Pose:
    inverse = quat_conj(pose[1])
    return (tuple(-v for v in quat_rotate(inverse, pose[0])), inverse)


def _link_pose(model: dict[str, Any], link: str) -> Pose:
    entry = model["links"][link]
    return (tuple(entry["position_in_root"]), tuple(entry["orientation_wxyz_in_root"]))


def pose_in(model: dict[str, Any], link: str, frame_link: str) -> Pose:
    """Zero-pose pose of `link` in the frame of `frame_link`."""
    return compose(invert(_link_pose(model, frame_link)), _link_pose(model, link))


# --- reading the USD ---------------------------------------------------------


def _r(values, digits=6):
    return [round(float(v) + 0.0, digits) for v in values]


def read_usd(usd_path: pathlib.Path | str, assets_root: pathlib.Path | str) -> dict[str, Any]:
    from pxr import Usd, UsdGeom, UsdPhysics

    usd_path, assets_root = pathlib.Path(usd_path), pathlib.Path(assets_root)
    stage = Usd.Stage.Open(str(usd_path))
    root = stage.GetDefaultPrim()
    everything = Usd.TraverseInstanceProxies(Usd.PrimAllPrimsPredicate)
    xforms = UsdGeom.XformCache()
    root_inverse = xforms.GetLocalToWorldTransform(root).GetInverse()

    def pose(prim, inverse):
        matrix = xforms.GetLocalToWorldTransform(prim) * inverse
        quat = matrix.ExtractRotationQuat()
        return _r(matrix.ExtractTranslation()), _r([quat.GetReal(), *quat.GetImaginary()])

    def link_of(prim):
        while prim and not prim.HasAPI(UsdPhysics.RigidBodyAPI):
            prim = prim.GetParent()
        return prim

    def limit(prim, attr):
        value = prim.GetAttribute(attr).Get() if prim.HasAttribute(attr) else None
        return None if value is None or math.isinf(value) else round(float(value), 4)

    links, joints, cameras = {}, {}, {}
    articulation_root = None
    for prim in Usd.PrimRange(root, everything):
        if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
            if articulation_root is not None:
                raise ValueError(f"two articulation roots: {articulation_root} and {prim.GetName()}")
            articulation_root = prim.GetName()
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            position, quat = pose(prim, root_inverse)
            links[prim.GetName()] = {"position_in_root": position, "orientation_wxyz_in_root": quat}
        kind = prim.GetTypeName()
        if kind.startswith("Physics") and kind.endswith("Joint"):
            joint = UsdPhysics.Joint(prim)
            schemas = prim.GetAppliedSchemas()
            mimic = None
            for rel in prim.GetRelationships():
                if "physxMimicJoint" in rel.GetName() and rel.GetName().endswith("referenceJoint"):
                    targets = rel.GetTargets()
                    mimic = targets[0].name if targets else None
            excluded = prim.GetAttribute("physics:excludeFromArticulation").Get()
            body0 = joint.GetBody0Rel().GetTargets()
            joints[prim.GetName()] = {
                "type": kind[len("Physics"):-len("Joint")].lower(),
                "active": prim.IsActive(),
                "body0": body0[0].name if body0 else None,  # None: the world
                "body1": joint.GetBody1Rel().GetTargets()[0].name,
                "lower_deg": limit(prim, "physics:lowerLimit"),
                "upper_deg": limit(prim, "physics:upperLimit"),
                "driven": any(s.startswith("PhysicsDriveAPI") for s in schemas) and mimic is None,
                "mimic_of": mimic,
                "excluded_from_articulation": bool(excluded),
            }
        if prim.IsA(UsdGeom.Camera):
            link = link_of(prim)
            position, quat = pose(prim, xforms.GetLocalToWorldTransform(link).GetInverse())
            camera = UsdGeom.Camera(prim)
            cameras[prim.GetName()] = {
                "prim": str(prim.GetPath().MakeRelativePath(root.GetPath())),
                "link": link.GetName(),
                "position_in_link": position,
                # USD camera axes: looks along -Z, +Y up
                "orientation_wxyz_in_link": quat,
                "focal_length": round(camera.GetFocalLengthAttr().Get(), 4),
                "horizontal_aperture": round(camera.GetHorizontalApertureAttr().Get(), 4),
                "vertical_aperture": round(camera.GetVerticalApertureAttr().Get(), 4),
                "fisheye": str(prim.GetAttribute("cameraProjectionType").Get() or "").startswith("fisheye"),
            }

    bounds = UsdGeom.BBoxCache(
        Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render, UsdGeom.Tokens.guide]
    )
    wheel = root.GetChild("chassis_lwheel_front_link2")
    wheel_range = bounds.ComputeWorldBound(wheel).ComputeAlignedRange()
    whole = bounds.ComputeWorldBound(root).ComputeAlignedRange()

    base = root.GetChild("base_link")
    shell = bounds.ComputeRelativeBound(base, base).ComputeAlignedRange()

    files = {}
    for layer in stage.GetUsedLayers():
        path = pathlib.Path(layer.realPath) if layer.realPath else None
        if path and path.is_file() and assets_root.resolve() in path.resolve().parents and path != usd_path:
            dest = path.resolve().relative_to(assets_root.resolve()).as_posix()
            files[dest] = hashlib.sha256(path.read_bytes()).hexdigest()

    return {
        "source": {"files": dict(sorted(files.items()))},
        "default_prim": root.GetName(),
        "articulation_root": articulation_root,
        "up_axis": str(UsdGeom.GetStageUpAxis(stage)),
        "meters_per_unit": float(UsdGeom.GetStageMetersPerUnit(stage)),
        "wheel_radius_m": round((wheel_range.GetMax()[2] - wheel_range.GetMin()[2]) / 2, 5),
        # how far the robot reaches below its root prim: spawn the root this far up
        "lowest_point_in_root_z_m": round(
            whole.GetMin()[2] - xforms.GetLocalToWorldTransform(root).ExtractTranslation()[2] + 0.0, 5
        ),
        # the box around base_link's own geometry, in base_link's frame
        "chassis_shell_in_base_link_m": {"min": _r(shell.GetMin(), 4), "max": _r(shell.GetMax(), 4)},
        "links": links,
        "joints": joints,
        "cameras": cameras,
    }
