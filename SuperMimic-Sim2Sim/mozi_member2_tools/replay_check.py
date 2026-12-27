"""Kinematic replay check of retargeted reference motions (no policy, no dynamics).

Sets the Mozi model to every reference frame and measures, with the MuJoCo collision geometry, the quantities the
upstream retarget scoring treats as red lines (tools/retarget_core/scoring.py):
  sole penetration   lowest point of the foot meshes below the floor; red line -6 mm
  ground penetration lowest point of any non-foot mesh below the floor (red line -3 mm)
  joint limits       violation of the MJCF hard limits (should be 0 after export clipping)
  joint speed        max |joint_vel|; red line 6.5 rad/s
  root angular speed max |root_ang_vel_w|; red line 12 rad/s
  frame rate         constant fps and frame count of the exported file
Usage (from the mozi_rl repository root):
  python replay_check.py --motions <dir with <clip>/<clip>.npz> --out <json> [--md <md>]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import mujoco
import numpy as np

from rl.tasks.supermimic import robot

RED = {"sole_m": -0.006, "ground_m": -0.003, "joint_speed_rad_s": 6.5, "root_ang_vel_rad_s": 12.0}
FOOT_BODIES = ("foot", "foot_2")


def mesh_lowest_z(model, data, geom_ids) -> float:
    lowest = np.inf
    for g in geom_ids:
        mid = model.geom_dataid[g]
        lo, hi = model.mesh_vertadr[mid], model.mesh_vertadr[mid] + model.mesh_vertnum[mid]
        verts = model.mesh_vert[lo:hi] @ data.geom_xmat[g].reshape(3, 3).T + data.geom_xpos[g]
        lowest = min(lowest, float(verts[:, 2].min()))
    return lowest


def check_clip(model, data, npz: Path) -> dict:
    with np.load(npz, allow_pickle=True) as d:
        joint_names = [str(x) for x in d["joint_names"].tolist()]
        body_names = [str(x) for x in d["body_names"].tolist()]
        jp, jv = np.asarray(d["joint_pos"]), np.asarray(d["joint_vel"])
        bp, bq = np.asarray(d["body_pos_w"]), np.asarray(d["body_quat_w"])
        bav = np.asarray(d["root_ang_vel_w"])
        fps = float(np.asarray(d["fps"]).ravel()[0])
    anchor = body_names.index("trunk")
    jids = [model.joint(n).id for n in joint_names]
    qadr = np.array([model.jnt_qposadr[j] for j in jids])
    limited = np.array([bool(model.jnt_limited[j]) for j in jids])
    lo = np.array([model.jnt_range[j][0] for j in jids])
    hi = np.array([model.jnt_range[j][1] for j in jids])
    name_of = lambda o, i: mujoco.mj_id2name(model, o, i) or ""
    foot_geoms = [g for g in range(model.ngeom) if name_of(mujoco.mjtObj.mjOBJ_BODY, model.geom_bodyid[g]) in FOOT_BODIES
                  and model.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH]
    other = {}
    for g in range(model.ngeom):
        body = name_of(mujoco.mjtObj.mjOBJ_BODY, model.geom_bodyid[g])
        if model.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH and body not in FOOT_BODIES:
            other.setdefault(body, []).append(g)
    sole, ground, ground_body = [], [], {}
    for t in range(jp.shape[0]):
        data.qpos[0:3] = bp[t, anchor]
        data.qpos[3:7] = bq[t, anchor]
        data.qpos[qadr] = jp[t]
        mujoco.mj_forward(model, data)
        sole.append(min(mesh_lowest_z(model, data, foot_geoms), 0.0) if foot_geoms else np.nan)
        for body, geoms in other.items():
            z = mesh_lowest_z(model, data, geoms)
            ground.append(z)
            ground_body[body] = min(ground_body.get(body, np.inf), z)
    sole, ground = np.asarray(sole), np.asarray(ground)
    violation = np.maximum(np.maximum(lo[None, :] - jp, jp - hi[None, :]), 0.0)
    violation[:, ~limited] = 0.0
    worst_ground = min(ground_body, key=ground_body.get) if ground_body else None
    red = []
    if foot_geoms and sole.min() < RED["sole_m"]:
        red.append(f"sole {sole.min() * 1000:.1f} mm < -6 mm")
    if ground.size and ground.min() < RED["ground_m"]:
        red.append(f"ground penetration {ground.min() * 1000:.1f} mm ({worst_ground})")
    if violation.max() > 0.0:
        red.append(f"joint limit violation {np.degrees(violation.max()):.2f} deg")
    speed = float(np.abs(jv).max())
    if speed > RED["joint_speed_rad_s"]:
        red.append(f"joint speed {speed:.2f} rad/s > 6.5")
    root_ang = float(np.linalg.norm(bav, axis=1).max())
    if root_ang > RED["root_ang_vel_rad_s"]:
        red.append(f"root angular speed {root_ang:.1f} rad/s > 12")
    return {
        "frames": int(jp.shape[0]),
        "fps": fps,
        "duration_s": jp.shape[0] / fps,
        "min_sole_z_mm": float(sole.min() * 1000) if foot_geoms else None,
        "frames_sole_below_red_line": int((sole < RED["sole_m"]).sum()) if foot_geoms else None,
        "min_other_body_z_mm": float(ground.min() * 1000) if ground.size else None,
        "lowest_other_body": worst_ground,
        "max_joint_limit_violation_deg": float(np.degrees(violation.max())),
        "max_joint_speed_rad_s": speed,
        "max_joint_speed_joint": joint_names[int(np.unravel_index(np.abs(jv).argmax(), jv.shape)[1])],
        "max_root_ang_vel_rad_s": root_ang,
        "root_z_min_max_m": [float(bp[:, anchor, 2].min()), float(bp[:, anchor, 2].max())],
        "red_lines": red,
        "red_line_thresholds": RED,
        "engine": f"mujoco {mujoco.__version__}",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--motions", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--md", type=Path, default=None)
    args = ap.parse_args()
    model = mujoco.MjModel.from_xml_path(str(robot.XML))
    data = mujoco.MjData(model)
    report = {}
    for npz in sorted(args.motions.glob("*/*.npz")):
        report[npz.parent.name] = check_clip(model, data, npz)
        row = report[npz.parent.name]
        print(f"{npz.parent.name:22s} frames={row['frames']:5d} sole={row['min_sole_z_mm']} mm "
              f"(frames < -6 mm: {row['frames_sole_below_red_line']}) other={row['min_other_body_z_mm']} mm "
              f"limit={row['max_joint_limit_violation_deg']:.2f} deg speed={row['max_joint_speed_rad_s']:.2f} rad/s "
              f"red={row['red_lines']}", flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.md:
        head = ["| clip | frames | fps | duration (s) | lowest sole point (mm) | frames below -6 mm | lowest other body point (mm) | joint limit violation (deg) | max joint speed (rad/s) | max root ang. speed (rad/s) | red lines |",
                "|---|---|---|---|---|---|---|---|---|---|---|"]
        for clip, r in report.items():
            f = lambda v, nd: "-" if v is None else f"{v:.{nd}f}"
            head.append(
                f"| {clip} | {r['frames']} | {r['fps']:.0f} | {r['duration_s']:.1f} | {f(r['min_sole_z_mm'], 1)} | "
                f"{r['frames_sole_below_red_line']} | {f(r['min_other_body_z_mm'], 1)} ({r['lowest_other_body']}) | "
                f"{r['max_joint_limit_violation_deg']:.2f} | {r['max_joint_speed_rad_s']:.2f} ({r['max_joint_speed_joint']}) | "
                f"{r['max_root_ang_vel_rad_s']:.1f} | {'; '.join(r['red_lines']) or 'none'} |"
            )
        args.md.write_text("\n".join(head) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
