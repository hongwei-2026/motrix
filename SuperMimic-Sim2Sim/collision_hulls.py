"""Precompute exact convex collision hulls instead of a truncated runtime hull.

MuJoCo uses convex mesh collision. Only the mesh-backed collision geoms get
replacement hull assets; visual meshes, body inertias and actuator data stay
unchanged. Every source vertex must be inside the hull, whose vertices are a
subset of the source. No decimation or convex decomposition is performed.
"""

import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco
import numpy as np


def prepare_hulls(scene: Path, output: Path) -> Path:
    from filelock import FileLock
    from scipy.spatial import ConvexHull, QhullError
    import trimesh

    output.mkdir(parents=True, exist_ok=True)
    with FileLock(str(output / "build.lock")):
        scene_tree = ET.parse(scene)
        includes = scene_tree.getroot().findall("include")
        if len(includes) != 1:
            raise ValueError("Expected the canonical G1 scene and one robot include")
        robot_path = (scene.parent / includes[0].attrib["file"]).resolve()
        robot = ET.parse(robot_path)
        compiler = robot.getroot().find("compiler")
        mesh_root = (robot_path.parent / compiler.get("meshdir", "")).resolve()
        compiler.set("meshdir", str(mesh_root))
        asset = robot.getroot().find("asset")
        meshes = {n.attrib["name"]: n for n in asset.findall("mesh")}
        geoms = [
            n
            for n in robot.getroot().find("worldbody").iter("geom")
            if "mesh" in n.attrib
            and (int(n.get("contype", "1")) or int(n.get("conaffinity", "1")))
        ]
        used = sorted({n.attrib["mesh"] for n in geoms})
        sources = {
            name: (mesh_root / meshes[name].attrib["file"]).resolve() for name in used
        }
        fingerprint = hashlib.sha256(
            scene.read_bytes()
            + robot_path.read_bytes()
            + str(scene.resolve()).encode()
            + b"".join(path.read_bytes() for path in sources.values())
        ).hexdigest()
        manifest_path = output / "manifest.json"
        if manifest_path.is_file():
            old = json.loads(manifest_path.read_text())
            if (
                old.get("fingerprint") == fingerprint
                and (output / "scene.xml").is_file()
            ):
                return output / "scene.xml"
        records = []
        for name in used:
            points = np.unique(
                np.asarray(
                    trimesh.load(sources[name], force="mesh", process=False).vertices
                ),
                axis=0,
            )
            try:
                hull = ConvexHull(points)
            except QhullError:
                records.append({"mesh": name, "status": "degenerate_unchanged"})
                continue
            vertex_ids = hull.vertices
            vertices = points[vertex_ids]
            remap = np.full(len(points), -1, dtype=np.int64)
            remap[vertex_ids] = np.arange(len(vertex_ids))
            faces = remap[hull.simplices]
            cross = np.cross(
                vertices[faces[:, 1]] - vertices[faces[:, 0]],
                vertices[faces[:, 2]] - vertices[faces[:, 0]],
            )
            reverse = (cross * hull.equations[:, :3]).sum(-1) < 0
            faces[reverse] = faces[reverse][:, [0, 2, 1]]
            outside = max(
                float(
                    (
                        points[i : i + 2048] @ hull.equations[:, :3].T
                        + hull.equations[:, 3]
                    ).max()
                )
                for i in range(0, len(points), 2048)
            )
            if outside > 1e-7:
                raise ValueError(
                    f"Hull does not contain source vertices: {name}: {outside}"
                )
            mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
            if not mesh.is_watertight:
                raise ValueError(f"Non-watertight hull: {name}")
            target = output / f"{name}.obj"
            with target.open("w") as stream:
                for v in vertices:
                    stream.write("v " + " ".join(f"{x:.17g}" for x in v) + "\n")
                for f in faces:
                    stream.write("f " + " ".join(str(int(x) + 1) for x in f) + "\n")
            duplicate = ET.fromstring(ET.tostring(meshes[name]))
            duplicate.set("name", "exact_hull_" + name)
            duplicate.set("file", str(target.resolve()))
            duplicate.attrib.pop("content_type", None)
            asset.append(duplicate)
            for geom in geoms:
                if geom.attrib["mesh"] == name:
                    geom.set("mesh", duplicate.attrib["name"])
            records.append(
                {
                    "mesh": name,
                    "status": "exact_convex_hull",
                    "source_sha256": hashlib.sha256(
                        sources[name].read_bytes()
                    ).hexdigest(),
                    "source_vertices": len(points),
                    "hull_vertices": len(vertices),
                    "hull_faces": len(faces),
                    "max_outside_m": outside,
                }
            )
        robot_target = output / "robot.xml"
        robot.write(robot_target, encoding="utf-8")
        includes[0].set("file", str(robot_target.resolve()))
        target_scene = output / "scene.xml"
        scene_tree.write(target_scene, encoding="utf-8")
        original = mujoco.MjModel.from_xml_path(str(scene))
        derived = mujoco.MjModel.from_xml_path(str(target_scene))
        for key in (
            "body_mass",
            "body_inertia",
            "body_pos",
            "body_quat",
            "jnt_pos",
            "jnt_axis",
            "dof_armature",
            "dof_damping",
            "actuator_gainprm",
            "actuator_biasprm",
            "actuator_forcerange",
            "actuator_ctrlrange",
        ):
            if not np.array_equal(getattr(original, key), getattr(derived, key)):
                raise ValueError(f"Hull preparation changed {key}")
        # Verify compiled convex supports in world coordinates, including all
        # mesh recentering/rotation performed by the MuJoCo compiler.
        data0, data1 = mujoco.MjData(original), mujoco.MjData(derived)
        mujoco.mj_forward(original, data0)
        mujoco.mj_forward(derived, data1)
        directions = np.random.default_rng(0).normal(size=(256, 3))
        directions /= np.linalg.norm(directions, axis=-1, keepdims=True)
        errors = []
        for geom in geoms:
            name = geom.attrib["name"]
            support = []
            for model, data in ((original, data0), (derived, data1)):
                g = model.geom(name).id
                m = int(model.geom_dataid[g])
                start, length = int(model.mesh_vertadr[m]), int(model.mesh_vertnum[m])
                vertices = (
                    model.mesh_vert[start : start + length]
                    @ data.geom_xmat[g].reshape(3, 3).T
                    + data.geom_xpos[g]
                )
                support.append((vertices @ directions.T).max(0))
            errors.append(float(np.abs(support[0] - support[1]).max()))
        max_support_error = max(errors)
        if max_support_error > 2e-6:
            raise ValueError(
                f"Compiled collision supports changed: {max_support_error}"
            )
        manifest_path.write_text(
            json.dumps(
                {
                    "fingerprint": fingerprint,
                    "source_scene": str(scene),
                    "scene": str(target_scene),
                    "collision_support_max_error_m": max_support_error,
                    "body_joint_actuator_arrays_unchanged": True,
                    "meshes": records,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            "EXACT_COLLISION_HULLS",
            len(records),
            "support_error",
            max_support_error,
            flush=True,
        )
        return target_scene
