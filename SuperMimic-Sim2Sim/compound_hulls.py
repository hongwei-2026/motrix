"""Split oversized convex colliders by planes, preserving their exact union.

Some native hull cookers have a face budget. A closed convex body can be split
into two half-space intersections instead of silently keeping a partial hull.
No visual mesh, robot mass, inertia, joint, or actuator parameter is changed.
"""

import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco
import numpy as np


def partition(points, budget):
    from scipy.spatial import ConvexHull

    hull = ConvexHull(points)
    vertices = points[hull.vertices]
    if len(hull.simplices) <= budget:
        return [vertices]
    axis = int(np.ptp(vertices, axis=0).argmax())
    cut = float(np.median(vertices[:, axis]))
    edges = np.unique(
        np.sort(
            np.concatenate(
                (
                    hull.simplices[:, [0, 1]],
                    hull.simplices[:, [1, 2]],
                    hull.simplices[:, [2, 0]],
                )
            ),
            axis=1,
        ),
        axis=0,
    )
    first, second = points[edges[:, 0]], points[edges[:, 1]]
    crossing = (first[:, axis] < cut) & (second[:, axis] > cut) | (
        second[:, axis] < cut
    ) & (first[:, axis] > cut)
    first, second = first[crossing], second[crossing]
    ratio = (cut - first[:, axis]) / (second[:, axis] - first[:, axis])
    section = first + ratio[:, None] * (second - first)
    section[:, axis] = cut
    left = np.unique(
        np.concatenate((vertices[vertices[:, axis] <= cut], section)), axis=0
    )
    right = np.unique(
        np.concatenate((vertices[vertices[:, axis] >= cut], section)), axis=0
    )
    if max(len(left), len(right)) >= len(points) * 1.5:
        raise ValueError("Convex partition did not make progress")
    return partition(left, budget) + partition(right, budget)


def write_hull(points, file):
    from scipy.spatial import ConvexHull

    hull = ConvexHull(points)
    faces = hull.simplices.copy()
    cross = np.cross(
        points[faces[:, 1]] - points[faces[:, 0]],
        points[faces[:, 2]] - points[faces[:, 0]],
    )
    flip = (cross * hull.equations[:, :3]).sum(-1) < 0
    faces[flip] = faces[flip][:, [0, 2, 1]]
    with file.open("w") as stream:
        for vertex in points:
            stream.write("v " + " ".join(f"{x:.17g}" for x in vertex) + "\n")
        for face in faces:
            stream.write("f " + " ".join(str(int(x) + 1) for x in face) + "\n")
    return hull


def prepare_compound_hulls(scene: Path, output: Path, budget=7500):
    from filelock import FileLock
    from scipy.spatial import ConvexHull
    import trimesh

    output.mkdir(parents=True, exist_ok=True)
    with FileLock(str(output / "build.lock")):
        document = ET.parse(scene)
        include = document.getroot().find("include")
        robot_path = (scene.parent / include.attrib["file"]).resolve()
        robot = ET.parse(robot_path)
        compiler = robot.getroot().find("compiler")
        mesh_root = (robot_path.parent / compiler.get("meshdir", "")).resolve()
        compiler.set("meshdir", str(mesh_root))
        assets = robot.getroot().find("asset")
        meshes = {n.attrib["name"]: n for n in assets.findall("mesh")}
        geoms = [
            n
            for n in robot.getroot().find("worldbody").iter("geom")
            if "mesh" in n.attrib
            and (int(n.get("contype", "1")) or int(n.get("conaffinity", "1")))
        ]
        source_paths = {
            n: (mesh_root / meshes[n].attrib["file"]).resolve()
            for n in sorted({g.attrib["mesh"] for g in geoms})
        }
        fingerprint = hashlib.sha256(
            str(scene.resolve()).encode()
            + str(budget).encode()
            + scene.read_bytes()
            + robot_path.read_bytes()
            + b"".join(p.read_bytes() for p in source_paths.values())
        ).hexdigest()
        manifest = output / "manifest.json"
        if (
            manifest.exists()
            and json.loads(manifest.read_text()).get("fingerprint") == fingerprint
        ):
            return output / "scene.xml"
        parents = {
            id(child): parent for parent in robot.getroot().iter() for child in parent
        }
        records = []
        changed_geoms = {}
        for name, path in source_paths.items():
            points = np.unique(
                np.asarray(trimesh.load(path, force="mesh", process=False).vertices),
                axis=0,
            )
            original_hull = ConvexHull(points)
            if len(original_hull.simplices) <= budget:
                continue
            parts = partition(points[original_hull.vertices], budget)
            part_nodes = []
            volumes = []
            outside = 0.0
            face_counts = []
            for index, part in enumerate(parts):
                target = output / f"{name}_part_{index}.obj"
                hull = write_hull(part, target)
                volumes.append(float(hull.volume))
                face_counts.append(len(hull.simplices))
                for start in range(0, len(part), 256):
                    outside = max(
                        outside,
                        float(
                            (
                                part[start : start + 256]
                                @ original_hull.equations[:, :3].T
                                + original_hull.equations[:, 3]
                            ).max()
                        ),
                    )
                node = ET.fromstring(ET.tostring(meshes[name]))
                node.set("name", f"compound_{name}_{index}")
                node.set("file", str(target.resolve()))
                node.attrib.pop("content_type", None)
                assets.append(node)
                part_nodes.append(node.attrib["name"])
            relative_volume_error = (
                abs(sum(volumes) - original_hull.volume) / original_hull.volume
            )
            if outside > 1e-8 or relative_volume_error > 1e-8:
                raise ValueError(
                    f"Compound hull changed convex volume: {name}, {outside}, {relative_volume_error}"
                )
            for geom in geoms:
                if geom.attrib["mesh"] != name:
                    continue
                parent = parents[id(geom)]
                position = list(parent).index(geom)
                parent.remove(geom)
                names = []
                for index, mesh_name in enumerate(part_nodes):
                    new_geom = ET.fromstring(ET.tostring(geom))
                    new_name = (
                        geom.attrib["name"]
                        if index == 0
                        else geom.attrib["name"] + f"_part_{index}"
                    )
                    new_geom.set("name", new_name)
                    new_geom.set("mesh", mesh_name)
                    parent.insert(position + index, new_geom)
                    names.append(new_name)
                changed_geoms[geom.attrib["name"]] = names
            records.append(
                {
                    "mesh": name,
                    "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "original_faces": len(original_hull.simplices),
                    "part_faces": face_counts,
                    "relative_volume_error": relative_volume_error,
                    "max_outside_m": outside,
                }
            )
        if not records:
            raise ValueError("No oversized colliders found")
        robot_target = output / "robot.xml"
        robot.write(robot_target, encoding="utf-8")
        include.set("file", str(robot_target.resolve()))
        target_scene = output / "scene.xml"
        document.write(target_scene, encoding="utf-8")
        before, after = (
            mujoco.MjModel.from_xml_path(str(scene)),
            mujoco.MjModel.from_xml_path(str(target_scene)),
        )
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
            if not np.array_equal(getattr(before, key), getattr(after, key)):
                raise ValueError(f"Compound hull changed {key}")
        data0, data1 = mujoco.MjData(before), mujoco.MjData(after)
        mujoco.mj_forward(before, data0)
        mujoco.mj_forward(after, data1)
        directions = np.random.default_rng(0).normal(size=(512, 3))
        directions /= np.linalg.norm(directions, axis=-1, keepdims=True)

        def support(model, data, names):
            values = []
            for name in names:
                g = model.geom(name).id
                m = int(model.geom_dataid[g])
                start, length = int(model.mesh_vertadr[m]), int(model.mesh_vertnum[m])
                vertices = (
                    model.mesh_vert[start : start + length]
                    @ data.geom_xmat[g].reshape(3, 3).T
                    + data.geom_xpos[g]
                )
                values.append((vertices @ directions.T).max(0))
            return np.stack(values).max(0)

        support_error = max(
            float(
                np.abs(
                    support(before, data0, [name]) - support(after, data1, parts)
                ).max()
            )
            for name, parts in changed_geoms.items()
        )
        if support_error > 2e-6:
            raise ValueError(f"Compound hull support mismatch: {support_error}")
        manifest.write_text(
            json.dumps(
                {
                    "fingerprint": fingerprint,
                    "source_scene": str(scene),
                    "scene": str(target_scene),
                    "collision_support_max_error_m": support_error,
                    "body_joint_actuator_arrays_unchanged": True,
                    "face_budget": budget,
                    "changed_geoms": changed_geoms,
                    "meshes": records,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            "EXACT_COMPOUND_HULLS",
            json.dumps(records),
            "support_error",
            support_error,
            flush=True,
        )
        return target_scene
