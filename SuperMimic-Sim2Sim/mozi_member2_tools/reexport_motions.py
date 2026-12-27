"""Re-export mozi_rl's bundled SuperMimic motions for the MOZI V1.1 model.

The NPZ files shipped in mozi_rl@db66e77 (`rl/tasks/supermimic/motion_reference/`) carry 24 bodies
(4 claw bodies) and metadata `robot: moziv1.0`, while the training loader requires the 20 bodies of
`moziv1.1-1128`. Their joint-space trajectories (`joint_pos`, root pose, `contact`) match the V1.1
kinematics, so each clip is passed through upstream's own `export_supermimic_npz` again, which
recomputes every body array with exact FK on `model/mjcf/robot_moziv1.1.xml`.

Run from the mozi_rl repository root:
    python <this file> --out /root/mozi_data/motions_v11 --report <report.json>
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import mujoco
import numpy as np

from rl.tasks.supermimic import robot
from rl.tasks.supermimic.motion import MotionLibrary
from tools.retarget_core.exporter import export_supermimic_npz
from tools.retarget_core.robot_model import load_moziv1_model

MOTION_ROOT = Path("rl/tasks/supermimic/motion_reference")
KEPT_META = (
    "clip_name", "head_mode", "loop_mode", "pad_s", "arm_boost", "deep_crouch", "sweep_mode",
    "cyclic_ready", "provenance", "scale_info", "repair_pass",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quat_angle_deg(qa: np.ndarray, qb: np.ndarray) -> float:
    dot = np.abs(np.sum(qa * qb, axis=-1)).clip(0.0, 1.0)
    return float(np.degrees(2.0 * np.arccos(dot)).max())


def fk_error(npz_path: Path, stride: int = 5) -> tuple[float, float]:
    model = mujoco.MjModel.from_xml_path("model/mjcf/robot_moziv1.1.xml")
    data = mujoco.MjData(model)
    z = np.load(npz_path, allow_pickle=False)
    qadr = np.array([int(model.jnt_qposadr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, n)]) for n in robot.TREE_JOINTS])
    pos_max, rot_max = 0.0, 0.0
    for t in range(0, z["joint_pos"].shape[0], stride):
        data.qpos[:] = 0.0
        data.qpos[:3] = z["root_pos_w"][t]
        data.qpos[3:7] = z["root_quat_w"][t]
        data.qpos[qadr] = z["joint_pos"][t]
        mujoco.mj_kinematics(model, data)
        pos_max = max(pos_max, float(np.linalg.norm(data.xpos[1:] - z["body_pos_w"][t], axis=-1).max()))
        rot_max = max(rot_max, quat_angle_deg(data.xquat[1:], z["body_quat_w"][t]))
    return pos_max * 1000.0, rot_max


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--report", type=Path, required=True)
    args = ap.parse_args()

    model = load_moziv1_model()
    assert tuple(model.body_names) == tuple(robot.TREE_BODIES), "MJCF body order differs from robot.TREE_BODIES"
    print(f"model: {model.mjcf_path.name} | bodies={len(model.body_names)} joints={len(model.joint_names)} mass={model.total_mass:.4f} kg")

    report = {"mozi_rl_commit": "db66e77", "mjcf": model.mjcf_path.name, "model_id": robot.MODEL_ID, "clips": {}}
    failed = []
    for src in sorted(MOTION_ROOT.glob("*/*.npz")):
        z = np.load(src, allow_pickle=False)
        meta = json.loads(str(z["metadata"]))
        out = (args.out / src.stem / src.name).resolve()
        before = {
            "robot_label": meta.get("robot"), "mjcf_label": meta.get("mjcf"),
            "frames": int(z["joint_pos"].shape[0]), "bodies": len(z["body_names"]),
        }
        q = z["joint_pos"].astype(np.float64)
        clip_delta = float(
            np.abs(np.clip(q, model.joint_limits[:, 0], model.joint_limits[:, 1]) - q).max()
        )
        new = export_supermimic_npz(
            out, model,
            root_pos=z["root_pos_w"], root_quat_wxyz=z["root_quat_w"], joint_pos=z["joint_pos"], contact=z["contact"],
            fps=50.0,
            metadata={k: meta[k] for k in KEPT_META if k in meta} | {
                "provenance": {**meta.get("provenance", {}), "reexport": (
                    "re-exported with tools.retarget_core.exporter.export_supermimic_npz (moziv1.1 FK) from the "
                    "bundled joint-space trajectory; original body list had 4 claw bodies")},
            },
        )
        # The re-export must change nothing except the body list and the two elbow body frames.
        names_old = [str(x) for x in z["body_names"].tolist()]
        keep = [i for i, n in enumerate(names_old) if n in robot.TREE_BODIES]
        non_elbow = [i for i, n in enumerate(names_old) if n in robot.TREE_BODIES and "elbow" not in n]
        non_elbow_new = [keep.index(i) for i in non_elbow]
        old = {k: z[k] for k in z.files if z[k].dtype.kind == "f"}
        # Frames untouched by the limit clip (and their neighbours, which feed the central differences)
        # must be bit-for-bit identical apart from the two elbow body frames.
        frame_clip = (np.maximum(model.joint_limits[:, 0] - q, q - model.joint_limits[:, 1]) > 1e-6).any(axis=1)
        clean = ~frame_clip
        clean[1:] &= clean[:-1]
        clean[:-1] &= clean[1:]
        stat = {
            **before,
            "clipped_frames": int(frame_clip.sum()),
            "clean_frames": int(clean.sum()),
            "joint_limit_clip_max_rad": float(clip_delta),
            "joint_pos_max_diff_rad": float(np.abs(new["joint_pos"] - old["joint_pos"]).max()),
            "root_pos_max_diff_m": float(np.abs(new["root_pos_w"] - old["root_pos_w"]).max()),
            "root_quat_max_diff": float(np.abs(new["root_quat_w"] - old["root_quat_w"]).max()),
            "clean_joint_pos_max_diff_rad": float(np.abs(new["joint_pos"][clean] - old["joint_pos"][clean]).max()) if clean.any() else None,
            "clean_non_elbow_body_pos_max_diff_m": float(np.abs(new["body_pos_w"][clean][:, non_elbow_new] - old["body_pos_w"][clean][:, non_elbow]).max()) if clean.any() else None,
            "clean_non_elbow_body_quat_max_diff": float(np.abs(new["body_quat_w"][clean][:, non_elbow_new] - old["body_quat_w"][clean][:, non_elbow]).max()) if clean.any() else None,
            "clean_non_elbow_body_angvel_max_diff": float(np.abs(new["body_ang_vel_w"][clean][:, non_elbow_new] - old["body_ang_vel_w"][clean][:, non_elbow]).max()) if clean.any() else None,
            "foot_pos_max_diff_m": float(np.abs(new["foot_pos_w"] - old["foot_pos_w"]).max()),
            "fk_pos_max_mm_v11": None, "fk_rot_max_deg_v11": None,
            "src_sha256": sha256(src), "out_sha256": sha256(out), "out": str(out),
        }
        MotionLibrary(out, device="cpu", cyclic=True)
        stat["fk_pos_max_mm_v11"], stat["fk_rot_max_deg_v11"] = fk_error(out)
        # The only tolerated changes are the exporter's own clip to the V1.1 hard limits (and what that
        # clip implies for velocities and bodies below the clipped joint) plus the elbow body frames.
        ok = (
            stat["fk_pos_max_mm_v11"] < 0.05 and stat["fk_rot_max_deg_v11"] < 0.1
            and stat["joint_pos_max_diff_rad"] <= stat["joint_limit_clip_max_rad"] + 1e-6
            and stat["joint_limit_clip_max_rad"] < 0.05
            and stat["root_pos_max_diff_m"] < 1e-7 and stat["root_quat_max_diff"] < 1e-6
            and stat["clean_joint_pos_max_diff_rad"] < 1e-7
            and stat["clean_non_elbow_body_pos_max_diff_m"] < 1e-6
            and stat["clean_non_elbow_body_quat_max_diff"] < 1e-4
            and stat["clean_non_elbow_body_angvel_max_diff"] < 1e-2
        )
        stat["ok"] = ok
        report["clips"][src.stem] = stat
        if not ok:
            failed.append(src.stem)
        print(
            f"{src.stem:20s} {before['robot_label']} {before['bodies']}b -> v1.1 20b | T={before['frames']:4d} | "
            f"limit_clip={clip_delta:.2e}rad on {stat['clipped_frames']:3d}f | "
            f"clean frames: q={stat['clean_joint_pos_max_diff_rad']:.1e}rad pos={stat['clean_non_elbow_body_pos_max_diff_m']:.1e}m | "
            f"FK(v1.1) {stat['fk_pos_max_mm_v11']:.4f}mm {stat['fk_rot_max_deg_v11']:.3f}deg | {'OK' if ok else 'FAIL'}"
        )

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(f"report -> {args.report}")
    if failed:
        print("FAILED clips:", failed)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
